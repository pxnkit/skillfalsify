# Originality and source boundaries

The implementation, synthetic benchmark, UI, documentation, tests, and generated experiment artifacts in this repository were authored for FALSIFY.

## Development inputs

Background reading was used only to identify the broad problem of deciding when a reusable agent procedure stops being safe or useful.

Supplied reference files are not included in the repository. Their prose, code, figures, tables, benchmark records, and reported results were not copied into the implementation or presented as FALSIFY outputs.

No external repository code, private benchmark records, model outputs, result tables, or paper figures are redistributed here.

## Repository-owned work

The following material was created specifically for this repository:

- The typed task and procedure schemas
- The deterministic MiniSkillFalsify fixture and its records
- The mutation registry and legality checks
- The paired execution, replay, search, minimization, calibration, and controller code
- The API, command line interface, dashboard, tests, reports, and documentation
- The generated branding image and architecture diagram

## Third-party boundaries

Runtime and development libraries are declared through standard Python and npm package metadata. Their code is not vendored as original work.

Optional public benchmark support is implemented through narrow adapters. Users install those dependencies separately and retain responsibility for their licenses and data terms.

External benchmark names identify compatibility targets only. No external dataset was downloaded, copied, or executed for the bundled results.

## Claims policy

The project does not claim ownership of general ideas such as procedural memory, paired evaluation, active testing, counterexample minimization, or selective prediction.

The reported measurements apply only to the versioned synthetic fixture and registered mutation mixture. The project does not claim external benchmark performance, superiority over published systems, or general safety for arbitrary agents.
