# ADR-0002: Groq as a development bridge to local models

- Status: Accepted
- Date: 2026-07-14

## Context

QueryPilot needs a reliable planning layer for natural-language to SQL translation, but the target production architecture described by the employer is local-first. For development speed, the initial implementation used Groq as a hosted API because it provided fast responses, structured JSON output, and a low-friction path to iterate on prompts and evaluation.

## Decision

We will continue to use Groq during development as a bridge to the final local-first architecture. This is a pragmatic choice for speed and experimentation, not a claim that the hosted API is the final deployment target. The current codebase is structured so that the planner can be swapped to a local model provider without changing the rest of the pipeline.

The explicit next milestone is migration from Groq to a local-first stack such as Ollama with Qwen2.5-Coder-7B or a similar model. That migration is not complete yet, and the repository should be understood as being in a transitional state rather than a finished local-model deployment.

## Consequences

The immediate benefit is faster iteration and a more dependable development loop. The downside is that the current system still depends on a hosted API and therefore inherits the operational constraints of network access, API rate limits, and external credentials. The project is now positioned to move toward the employer’s stated target architecture, but that migration remains the next concrete milestone rather than a completed capability.
