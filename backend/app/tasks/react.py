import json
import time
from typing import Any

from app.errors import StepLimitReachedError, ToolNotAllowedError
from app.providers.base import CallOptions
from app.providers.guarded import GuardedProviderClient
from app.schemas.reasoning import ReActStepOutput
from app.tools.allowlist import ALLOWLISTED_TOOLS, execute_allowlisted_tool

REACT_SYSTEM_PROMPT = (
    "You are a ReAct reasoning agent. At each step, return strict JSON: "
    '{"thought": "brief reasoning", "action": "calculator" | "lookup_fact" | "finish", "action_input": {...}}. '
    f"Available tools: {json.dumps(ALLOWLISTED_TOOLS)}. "
    'When ready to answer, use action="finish" with action_input={"answer": "..."}.'
)


def run_react(
    client: GuardedProviderClient,
    question: str,
    *,
    max_steps: int = 6,
    model: str = "gpt-4o-mini",
    max_output_tokens: int = 512,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    capped_steps = min(max_steps, client.settings.max_react_steps)
    messages = [
        {"role": "system", "content": REACT_SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    trajectory: list[dict[str, Any]] = []

    for step_num in range(1, capped_steps + 1):
        options = CallOptions(
            model=model,
            temperature=0.0,
            max_output_tokens=max_output_tokens,
            json_mode=True,
            sample_index=step_num - 1,
            task_hint="react",
        )
        step_out, _ = client.call_validated(messages, options, ReActStepOutput)

        client.tracer.record(
            "react_thought_action",
            {
                "step": step_num,
                "thought": step_out.thought,
                "action": step_out.action,
                "action_input": step_out.action_input,
            },
        )

        if step_out.action == "finish":
            final_answer = str(step_out.action_input.get("answer", "")).strip()
            if not final_answer:
                final_answer = step_out.thought
            trajectory.append(
                {
                    "step": step_num,
                    "thought": step_out.thought,
                    "action": "finish",
                    "action_input": step_out.action_input,
                    "observation": None,
                }
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            client.tracer.record(
                "react_finished",
                {"step": step_num, "termination": "explicit_finish", "answer": final_answer},
            )
            return {
                "mode": "react",
                "answer": final_answer,
                "termination": "explicit_finish",
                "steps_used": step_num,
                "max_steps": capped_steps,
                "trajectory": trajectory,
                "latency_ms": round(elapsed_ms, 2),
            }

        # Execute allowlisted tool
        t_tool = time.perf_counter()
        try:
            observation = execute_allowlisted_tool(step_out.action, step_out.action_input)
        except ToolNotAllowedError:
            raise
        except Exception as exc:
            observation = f"TOOL_ERROR: {exc}"
        tool_ms = (time.perf_counter() - t_tool) * 1000.0

        client.tracer.record(
            "react_observation",
            {
                "step": step_num,
                "tool": step_out.action,
                "observation": observation,
            },
            duration_ms=tool_ms,
        )

        trajectory.append(
            {
                "step": step_num,
                "thought": step_out.thought,
                "action": step_out.action,
                "action_input": step_out.action_input,
                "observation": observation,
            }
        )

        messages.append({"role": "assistant", "content": step_out.model_dump_json()})
        messages.append({"role": "user", "content": f"Observation: {observation}"})

    # Hard cap reached without finish
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    client.tracer.record(
        "react_step_limit_reached",
        {
            "max_steps": capped_steps,
            "termination": "step_limit_reached",
            "message": f"ReAct loop terminated after reaching hard cap of {capped_steps} steps.",
        },
        duration_ms=elapsed_ms,
    )
    raise StepLimitReachedError(
        f"ReAct loop terminated after reaching hard cap of {capped_steps} steps.",
        details={
            "mode": "react",
            "termination": "step_limit_reached",
            "steps_used": capped_steps,
            "max_steps": capped_steps,
            "trajectory": trajectory,
            "latency_ms": round(elapsed_ms, 2),
        },
    )
