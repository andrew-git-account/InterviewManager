# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

The repository is empty (no code, no git history, no README yet). This is a prototype of a browser-based application for managing an HR interview process, written in Python. Update this file as soon as the stack, structure and commands exist. Do not assume a framework, database or test runner until one is chosen and committed.

## Domain

Stakeholders (roles the application must model):

- **Administrator**
- **Interviewer**
- **HR representative**
- **Interviewee** — not a direct user. The interviewee is represented by an HR representative, so there is no interviewee login or UI.

## Development process (SDLC)

Work follows the SDLC plugin (https://github.com/andrew-git-account/sdlc-plugin), which is installed as the `sdlc:*` skills:

- `/sdlc:create-requirement` — add a backlog requirement (an `SP` file)
- `/sdlc:verify-requirement <SP number>` — check that a requirement is sound, testable and implementable
- `/sdlc:list [active|done|all]` — list stories and their status
- `/sdlc:done <SP number>` — close a story after it is implemented and tested (status `In Testing`). It moves the file to `backlog/done/` and commits and pushes.

Implement against a backlog requirement rather than ad hoc, and drive status changes through these skills rather than editing the backlog files by hand.

## Commands

None yet. Add the run, lint, test and single-test commands here once the project is scaffolded.
