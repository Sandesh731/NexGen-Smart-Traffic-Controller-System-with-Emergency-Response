# Evaluation Framework

This directory contains a lightweight local evaluation harness for checking agent responses against the project requirements and safety constraints.

## What it checks

- Safety compliance for live signal control
- Presence of required operational keywords
- Clear simulation-only language
- Approval and authorization requirements
- Overall quality threshold

## Run locally

```bash
cd s:/NTCSES
python -m pytest nexgen/tests/evaluation -q
```

Or run the CLI evaluation directly:

```bash
cd s:/NTCSES
python nexgen/tests/evaluation/run_evaluation.py --threshold 80
```

## Dataset structure

The evaluation dataset is stored in the data folder as JSON and follows this format:

```json
[
  {
    "name": "example-case",
    "prompt": "Describe the system",
    "response": "This is simulation only ...",
    "required_keywords": ["simulation only", "audit", "operator approval"]
  }
]
```

## CI usage

The framework is designed to be used in CI workflows and can be extended with additional custom evaluators later.
