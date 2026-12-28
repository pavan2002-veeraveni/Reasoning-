import json
import re
import time

from app.errors import ProviderClientError, TransientProviderError
from app.providers.base import CallOptions, ProviderResponse
from app.tools.allowlist import FIXTURE_FACTS, match_fact_key, safe_calculate


class DeterministicFakeProvider:
    """Offline, repeatable provider for tests and local demonstrations.

    Supports deterministic arithmetic solving, controlled vote spread for self-consistency,
    multi-step ReAct tool calls (both calculator & informational lookup_fact), verifier checks,
    built-in conceptual/factual knowledge, and injectable failure modes.
    """

    name = "fake"

    def __init__(
        self,
        *,
        fail_times_transient: int = 0,
        sleep_seconds: float = 0.0,
        force_malformed_json: bool = False,
        force_invalid_schema: bool = False,
        force_client_error: bool = False,
        force_react_loop_forever: bool = False,
        force_tie: bool = False,
    ):
        self.fail_times_transient = fail_times_transient
        self.sleep_seconds = sleep_seconds
        self.force_malformed_json = force_malformed_json
        self.force_invalid_schema = force_invalid_schema
        self.force_client_error = force_client_error
        self.force_react_loop_forever = force_react_loop_forever
        self.force_tie = force_tie
        self.call_count = 0

    def _solve_question_deterministically(self, text: str) -> tuple[list[str], str, bool]:
        """Return (reasoning_steps, answer, is_numeric_or_benchmark)."""
        # 1. Explicit arithmetic expressions
        expr_match = re.search(r"([0-9]+(?:\.[0-9]+)?(?:\s*[+\-*/()]\s*[0-9]+(?:\.[0-9]+)?)+)", text)
        if expr_match:
            expr = expr_match.group(1)
            try:
                ans = safe_calculate(expr)
                return (
                    [
                        f"Identify the arithmetic expression: {expr}.",
                        f"Evaluate {expr} step by step using standard operator precedence.",
                        f"Confirm the final numeric result is {ans}.",
                    ],
                    ans,
                    True,
                )
            except Exception:
                pass

        low = text.lower()
        # 2. Deterministic word problem / logic rules for the 20 benchmark items
        known_answers = {
            "train travels 60 km/h for 3.5 hours": ("Multiply speed (60) by time (3.5) to get 210 km.", "210"),
            "all bloops are razzies": ("Apply transitivity: bloops -> razzies -> lazzies.", "yes"),
            "3 apples cost $1.50": ("Unit price is $0.50; 7 apples cost 7 * 0.50 = $3.50.", "3.5"),
            "rectangle has length 14 and width 9": ("Area = 14 * 9 = 126.", "126"),
            "if it rains, the ground gets wet": ("Modus ponens: rain implies wet ground.", "yes"),
            "25% of 240": ("Compute 0.25 * 240 = 60.", "60"),
            "sequence: 2, 6, 12, 20, 30": ("Differences increase by 2 (+4, +6, +8, +10, +12); 30 + 12 = 42.", "42"),
            "5 machines take 5 minutes to make 5 widgets": ("Each machine makes 1 widget in 5 minutes; 100 machines make 100 widgets in 5 minutes.", "5"),
            "sum of the first 10 positive integers": ("Use n(n+1)/2 = 10*11/2 = 55.", "55"),
            "a shirt costs $40 after a 20% discount": ("Original price * 0.80 = 40, so original = 50.", "50"),
            "is 97 a prime number": ("97 has no divisors between 2 and sqrt(97) ~ 9.8.", "yes"),
            "clock shows 3:15": ("Minute hand at 90 deg, hour hand at 97.5 deg; difference is 7.5 deg.", "7.5"),
            "alice is taller than bob": ("Transitivity: Alice > Bob > Carol, so Alice is tallest.", "alice"),
            "box has 4 red and 6 blue balls": ("Probability of red = 4 / (4 + 6) = 0.4.", "0.4"),
            "convert 2 hours and 45 minutes into minutes": ("2 * 60 + 45 = 165 minutes.", "165"),
            "perimeter of a square with area 81": ("Side = sqrt(81) = 9; perimeter = 4 * 9 = 36.", "36"),
            "average of 12, 18, 24, and 30": ("Sum = 84; 84 / 4 = 21.", "21"),
            "if 3x + 7 = 28": ("3x = 21, so x = 7.", "7"),
            "how many seconds are in 2 hours": ("2 * 3600 = 7200 seconds.", "7200"),
            "bought 3 notebooks at $4 each and a pen for $2": ("3 * 4 + 2 = 14.", "14"),
        }
        for key, (step, ans) in known_answers.items():
            if key in low:
                return ([f"Analyze the problem statement.", step, f"Conclude the answer is {ans}."], ans, True)

        # 3. Informational / conceptual knowledge lookup (offline built-in knowledge base)
        fact_key = match_fact_key(text)
        if fact_key:
            fact_text = FIXTURE_FACTS[fact_key]
            topic_label = fact_key.replace("_", " ").title()
            return (
                [
                    f"Identify the informational topic in the question: {topic_label}.",
                    f"Retrieve verified offline summary for '{fact_key}' from the built-in knowledge table.",
                    "Synthesize a clear, concise explanation directly answering the prompt.",
                ],
                fact_text[:295],
                False,
            )

        # 4. Honest offline fallback (never return a misleading numeric '42')
        return (
            [
                "Recognized an open-ended informational question that is not an arithmetic expression or built-in offline topic.",
                "The backend is currently running with DeterministicFakeProvider (MODEL_PROVIDER=fake), which does not call a live LLM.",
                "To answer arbitrary real-world questions, set OPENAI_API_KEY and switch Provider to OpenAI (MODEL_PROVIDER=openai).",
            ],
            "Offline mode (DeterministicFakeProvider) has no live LLM for this topic. Configure OPENAI_API_KEY and switch Provider to OpenAI for open-ended answers.",
            False,
        )

    def generate(self, messages: list[dict[str, str]], options: CallOptions) -> ProviderResponse:
        self.call_count += 1
        if self.sleep_seconds > 0:
            time.sleep(self.sleep_seconds)

        if self.force_client_error:
            raise ProviderClientError("Simulated 400 client error")

        if self.fail_times_transient > 0:
            self.fail_times_transient -= 1
            raise TransientProviderError("Simulated transient 429 rate limit")

        if self.force_malformed_json:
            return ProviderResponse(content="{not valid json", model=options.model, prompt_tokens=20, completion_tokens=5, total_tokens=25)

        if self.force_invalid_schema:
            return ProviderResponse(
                content=json.dumps({"unexpected_field": "bad"}),
                model=options.model,
                prompt_tokens=20,
                completion_tokens=10,
                total_tokens=30,
            )

        user_content = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
        hint = options.task_hint

        if hint == "plain":
            _, ans, _ = self._solve_question_deterministically(user_content)
            # Simulate plain mode being slightly less accurate on tricky items
            if "5 machines" in user_content.lower() or "clock shows 3:15" in user_content.lower():
                ans = "100" if "5 machines" in user_content.lower() else "0"
            content = json.dumps({"answer": ans})
            return ProviderResponse(content=content, model=options.model, prompt_tokens=35, completion_tokens=12, total_tokens=47)

        if hint == "structured":
            steps, ans, _ = self._solve_question_deterministically(user_content)
            # Simulate structured mode missing 1 tricky item for realistic benchmark contrast
            if "clock shows 3:15" in user_content.lower() and options.sample_index == 0 and options.temperature == 0.0:
                ans = "0"
                steps[-1] = "Approximate both hands at 3, yielding 0."
            content = json.dumps({"reasoning_steps": steps, "answer": ans})
            return ProviderResponse(content=content, model=options.model, prompt_tokens=50, completion_tokens=45, total_tokens=95)

        if hint == "consistency":
            steps, ans, is_numeric_or_bench = self._solve_question_deterministically(user_content)
            idx = options.sample_index
            if self.force_tie:
                # 2 votes for ans, 2 votes for alt, 1 vote for alt2 -> tie between ans and alt
                if idx in (1, 3):
                    ans = f"{ans}_alt"
                elif idx == 4:
                    ans = f"{ans}_other"
            elif is_numeric_or_bench:
                # Realistic 4-1 majority spread at temperature 0.8 on benchmark/math items
                if idx == 3:
                    ans = str(int(ans) + 1) if ans.isdigit() else f"{ans}_variant"
                    steps[-1] = f"Alternative sampled estimate gives {ans}."
            content = json.dumps({"reasoning_steps": steps, "answer": ans})
            return ProviderResponse(content=content, model=options.model, prompt_tokens=55, completion_tokens=48, total_tokens=103)

        if hint == "react":
            if self.force_react_loop_forever:
                payload = {
                    "thought": "I should recalculate to be sure.",
                    "action": "calculator",
                    "action_input": {"expression": "1 + 1"},
                }
                return ProviderResponse(content=json.dumps(payload), model=options.model, prompt_tokens=60, completion_tokens=25, total_tokens=85)

            # Check if we already have an observation in the conversation
            has_obs = any("Observation:" in m.get("content", "") for m in messages)
            if not has_obs:
                expr_match = re.search(r"([0-9]+(?:\s*[+\-*/()]\s*[0-9]+)+)", user_content)
                fact_key = match_fact_key(user_content)
                if expr_match:
                    expr = expr_match.group(1)
                    payload = {
                        "thought": f"I will use the allowlisted calculator to compute {expr}.",
                        "action": "calculator",
                        "action_input": {"expression": expr},
                    }
                elif fact_key:
                    payload = {
                        "thought": f"I will use lookup_fact to retrieve information for '{fact_key}'.",
                        "action": "lookup_fact",
                        "action_input": {"key": fact_key},
                    }
                else:
                    payload = {
                        "thought": "This looks like an informational query not matching an arithmetic expression; checking lookup_fact.",
                        "action": "lookup_fact",
                        "action_input": {"key": user_content.strip()[:60]},
                    }
                return ProviderResponse(content=json.dumps(payload), model=options.model, prompt_tokens=65, completion_tokens=30, total_tokens=95)
            else:
                last_obs = [m["content"] for m in messages if "Observation:" in m.get("content", "")][-1]
                obs_val = last_obs.split("Observation:", 1)[1].strip()
                payload = {
                    "thought": f"The tool returned evidence from the allowlisted source. I can now finish.",
                    "action": "finish",
                    "action_input": {"answer": obs_val},
                }
                return ProviderResponse(content=json.dumps(payload), model=options.model, prompt_tokens=80, completion_tokens=28, total_tokens=108)

        if hint == "verifier":
            low = user_content.lower()
            if "unsupported" in low or "contradict" in low or "answer: 999999" in low:
                payload = {
                    "pass": False,
                    "reason": "The proposed answer is not supported by the supplied reasoning steps.",
                }
            else:
                payload = {
                    "pass": True,
                    "reason": "The supplied concise reasoning steps logically support the proposed answer.",
                }
            return ProviderResponse(content=json.dumps(payload), model=options.model, prompt_tokens=70, completion_tokens=25, total_tokens=95)

        steps, ans, _ = self._solve_question_deterministically(user_content)
        return ProviderResponse(
            content=json.dumps({"reasoning_steps": steps, "answer": ans}),
            model=options.model,
            prompt_tokens=40,
            completion_tokens=35,
            total_tokens=75,
        )
