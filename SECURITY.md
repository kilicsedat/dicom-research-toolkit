# Security and privacy policy

## Never share patient data
Do not attach real DICOM files, screenshots of real images or metadata, logs, report files
(`outcomes.csv`, `audit.csv`, key files) or secret files to issues, pull requests or discussions.
Use synthetic data (see `tests/synth.py`) to reproduce problems.

## Reporting a vulnerability
Please do not open a public issue for security problems, especially anything that could cause
identifiers to leak through the anonymizer. Use GitHub's private "Report a vulnerability" feature
on this repository (Security tab), or contact the maintainer directly. <!-- add contact email -->

## Scope and honesty
This project is not certified for clinical use and is not a validated de-identification product.
It has not had an independent security audit.
