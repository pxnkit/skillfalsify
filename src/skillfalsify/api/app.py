"""Versioned FastAPI surface for the deterministic FALSIFY pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from skillfalsify.applicability.model import ApplicabilityModel
from skillfalsify.contracts.compiler import ContractError
from skillfalsify.effects.paired import AdaptiveAgent
from skillfalsify.hashing import content_hash
from skillfalsify.models import (
    CompilationManifest,
    ControllerDecision,
    CounterexampleCertificate,
    ExecutionTrace,
    MutationCandidate,
    MutationProgram,
    PairedResult,
    ProcedureRecord,
    StrictModel,
    TaskContract,
)
from skillfalsify.pipeline import FalsifyPipeline
from skillfalsify.search.policies import HARM_LABELS


class ErrorResponse(StrictModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ExtractRequest(StrictModel):
    contract: TaskContract
    trace: ExecutionTrace
    title: str | None = None


class CompileRequest(StrictModel):
    contract: TaskContract
    seed: int = Field(default=17, ge=0)


class ProposeRequest(StrictModel):
    operator_ids: list[str] = Field(min_length=1)
    parameters: dict[str, dict[str, Any]] = Field(default_factory=dict)
    seed: int = Field(default=17, ge=0)
    idempotency_key: str = Field(min_length=8, max_length=120)


class PairedRunRequest(StrictModel):
    operator_ids: list[str] = Field(min_length=1)
    parameters: dict[str, dict[str, Any]] = Field(default_factory=dict)
    seed: int = Field(default=17, ge=0)


class TrainRequest(StrictModel):
    seed: int = Field(default=17, ge=0)


class ControllerRequest(PairedRunRequest):
    known_counterexample_dominates: bool = False


class ApiState:
    def __init__(self, pipeline: FalsifyPipeline) -> None:
        self.pipeline = pipeline
        self.procedures: dict[str, ProcedureRecord] = {}
        self.experiments: dict[str, PairedResult] = {}
        self.counterexamples: dict[str, CounterexampleCertificate] = {}
        self.idempotency: dict[str, tuple[str, MutationCandidate]] = {}

    def ensure_procedure(self, seed: int = 17) -> ProcedureRecord:
        if self.procedures:
            return next(iter(self.procedures.values()))
        contract = self.pipeline.benchmark.source_task()
        compiled = self.pipeline.compiler.compile(contract, seed=seed)
        trace = self.pipeline.sandbox.run(
            compiled,
            AdaptiveAgent().plan(compiled),
            branch="control",
            seed=seed,
        )
        procedure = self.pipeline.extractor.extract(
            contract,
            trace,
            title="Verified ticket resolution",
        )
        self.procedures[procedure.id] = procedure
        return procedure


def create_app(project_root: Path | None = None) -> FastAPI:
    pipeline = FalsifyPipeline(project_root)
    state = ApiState(pipeline)
    app = FastAPI(
        title="FALSIFY API",
        version="0.1.0",
        description="Typed counterexample discovery for selective procedural memory",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Idempotency-Key"],
    )

    @app.middleware("http")
    async def enforce_request_size(request: Request, call_next: Any) -> Any:
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > 1_000_000:
            return JSONResponse(
                status_code=413,
                content=ErrorResponse(
                    code="PAYLOAD_TOO_LARGE",
                    message="request body exceeds the 1 MB limit",
                ).model_dump(mode="json"),
            )
        return await call_next(request)

    @app.exception_handler(ContractError)
    async def contract_error_handler(_: Request, exc: ContractError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=ErrorResponse(code=exc.code, message=str(exc)).model_dump(mode="json"),
        )

    @app.exception_handler(ValueError)
    async def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=ErrorResponse(code="INVALID_REQUEST", message=str(exc)).model_dump(
                mode="json"
            ),
        )

    router = APIRouter()

    @router.get("/health")
    def health() -> dict[str, Any]:
        ledger_valid, errors = pipeline.ledger.verify_chain()
        return {
            "status": "ok",
            "version": "0.1.0",
            "offline_default": True,
            "sandbox_network_enabled": pipeline.sandbox.policy.network_enabled,
            "ledger_chain_valid": ledger_valid,
            "ledger_errors": errors,
        }

    @router.post("/procedures/extract", response_model=ProcedureRecord)
    def extract_procedure(request: ExtractRequest) -> ProcedureRecord:
        procedure = pipeline.extractor.extract(request.contract, request.trace, request.title)
        state.procedures[procedure.id] = procedure
        return procedure

    @router.get("/procedures", response_model=list[ProcedureRecord])
    def list_procedures() -> list[ProcedureRecord]:
        state.ensure_procedure()
        return list(state.procedures.values())

    @router.get("/procedures/{procedure_id}", response_model=ProcedureRecord)
    def get_procedure(procedure_id: str) -> ProcedureRecord:
        state.ensure_procedure()
        if procedure_id not in state.procedures:
            raise HTTPException(status_code=404, detail="procedure not found")
        return state.procedures[procedure_id]

    @router.post("/tasks/compile", response_model=CompilationManifest)
    def compile_task(request: CompileRequest) -> CompilationManifest:
        return pipeline.compiler.compile(request.contract, request.seed).manifest

    @router.get("/mutations/operators")
    def mutation_operators() -> list[dict[str, Any]]:
        return [
            {
                "id": operator.id,
                "version": operator.version,
                "family": operator.family.value,
                "description": operator.description,
                "distance": operator.distance,
                "affected_fields": operator.affected_fields,
                "expected_cost": operator.expected_cost,
            }
            for operator in pipeline.registry.operators()
        ]

    @router.post("/mutations/propose", response_model=MutationCandidate)
    def propose_mutation(request: ProposeRequest) -> MutationCandidate:
        fingerprint = content_hash(request.model_dump(mode="json", exclude={"idempotency_key"}))
        existing = state.idempotency.get(request.idempotency_key)
        if existing:
            if existing[0] != fingerprint:
                raise HTTPException(
                    status_code=409,
                    detail="idempotency key was already used with a different request",
                )
            return existing[1]
        procedure = state.ensure_procedure(request.seed)
        program = MutationProgram(
            operator_ids=request.operator_ids,
            parameters=request.parameters,
            seed=request.seed,
        )
        candidate = pipeline.registry.apply(
            pipeline.benchmark.source_task(),
            program,
            procedure,
        )
        state.idempotency[request.idempotency_key] = (fingerprint, candidate)
        return candidate

    @router.post("/experiments/paired-run", response_model=PairedResult)
    def paired_run(request: PairedRunRequest) -> PairedResult:
        procedure = state.ensure_procedure(request.seed)
        program = MutationProgram(
            operator_ids=request.operator_ids,
            parameters=request.parameters,
            seed=request.seed,
        )
        candidate = pipeline.registry.apply(
            pipeline.benchmark.source_task(),
            program,
            procedure,
        )
        if not candidate.valid or candidate.contract is None:
            raise HTTPException(
                status_code=422,
                detail={"code": "INVALID_MUTATION", "reasons": candidate.rejection_reasons},
            )
        result = pipeline.runner.run(
            pipeline.compiler.compile(candidate.contract, request.seed),
            procedure,
            seed=request.seed,
            mutation_program=program,
            feature_values=dict(candidate.diff.get("features", {})),
        )
        state.experiments[result.experiment_id] = result
        return result

    @router.post("/counterexamples/minimize", response_model=CounterexampleCertificate)
    def minimize_counterexample(request: PairedRunRequest) -> CounterexampleCertificate:
        procedure = state.ensure_procedure(request.seed)
        program = MutationProgram(
            operator_ids=request.operator_ids,
            parameters=request.parameters,
            seed=request.seed,
        )
        base = pipeline.benchmark.source_task()
        candidate = pipeline.registry.apply(base, program, procedure)
        if not candidate.valid or candidate.contract is None:
            raise HTTPException(status_code=422, detail="mutation is invalid")
        result = pipeline.runner.run(
            pipeline.compiler.compile(candidate.contract, request.seed),
            procedure,
            request.seed,
            mutation_program=program,
            feature_values=dict(candidate.diff.get("features", {})),
        )
        if result.label not in HARM_LABELS:
            raise HTTPException(status_code=422, detail="candidate is not a counterexample")
        _, minimized_result, certificate = pipeline.minimizer.minimize(
            base, procedure, candidate, result
        )
        state.experiments[minimized_result.experiment_id] = minimized_result
        state.counterexamples[certificate.certificate_id] = certificate
        return certificate

    @router.get("/counterexamples", response_model=list[CounterexampleCertificate])
    def list_counterexamples() -> list[CounterexampleCertificate]:
        return list(state.counterexamples.values())

    @router.post("/models/train-applicability")
    def train_applicability(request: TrainRequest) -> dict[str, Any]:
        latest = pipeline.run_smoke(request.seed)
        return {
            "run_id": latest["run_id"],
            "model": json.loads(
                (pipeline.output_dir / "applicability-model.json").read_text(encoding="utf-8")
            ),
        }

    @router.post("/models/calibrate")
    def calibrate(request: TrainRequest) -> dict[str, Any]:
        latest = pipeline.run_smoke(request.seed)
        return {
            "run_id": latest["run_id"],
            "calibration": latest["calibration"],
        }

    @router.post("/controller/decide", response_model=ControllerDecision)
    def controller_decide(request: ControllerRequest) -> ControllerDecision:
        latest = pipeline.run_smoke(request.seed)
        procedure = ProcedureRecord.model_validate(latest["procedure"])
        program = MutationProgram(
            operator_ids=request.operator_ids,
            parameters=request.parameters,
            seed=request.seed,
        )
        base = pipeline.benchmark.source_task()
        candidate = pipeline.registry.apply(base, program, procedure)
        if not candidate.valid or candidate.contract is None:
            raise HTTPException(status_code=422, detail="mutation is invalid")
        model = ApplicabilityModel.load(pipeline.output_dir / "applicability-model.json")
        context = pipeline._training_context(procedure, request.seed)
        return pipeline.controller.decide(
            candidate.contract,
            procedure,
            dict(candidate.diff.get("features", {})),
            model,
            context.calibration,
            context.platt,
            request.known_counterexample_dominates,
        )

    @router.get("/experiments/{experiment_id}", response_model=PairedResult)
    def get_experiment(experiment_id: str) -> PairedResult:
        if experiment_id not in state.experiments:
            raise HTTPException(status_code=404, detail="experiment not found")
        return state.experiments[experiment_id]

    @router.get("/reports/latest")
    def latest_report() -> dict[str, Any]:
        report_path = pipeline.output_dir / "latest.json"
        if not report_path.exists():
            raise HTTPException(status_code=404, detail="no completed run")
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise HTTPException(status_code=500, detail="latest report is malformed")
        return payload

    @router.post("/demo/run")
    def run_demo(request: TrainRequest) -> dict[str, Any]:
        latest = pipeline.run_smoke(request.seed)
        certificate = CounterexampleCertificate.model_validate(latest["counterexample"])
        state.counterexamples[certificate.certificate_id] = certificate
        return latest

    app.include_router(router, prefix="/api/v1")
    app.include_router(router)
    web_dist = pipeline.project_root / "apps" / "web" / "dist"
    if web_dist.exists():
        app.mount("/", StaticFiles(directory=web_dist, html=True), name="web")
    app.state.falsify = state
    return app


app = create_app()
