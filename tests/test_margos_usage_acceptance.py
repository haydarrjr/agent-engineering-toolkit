"""Real-call admission versus non-executable fixture regression."""
import copy
import unittest

from test_margos_policy import mod as routing, state, answers


class CountingProvider:
    def __init__(self):
        self.calls = 0
        self.delegate = routing.FixtureReflexProvider(answers())

    def evaluate(self, request, questions):
        self.calls += 1
        return self.delegate.evaluate(request, questions)


class UsageAcceptance(unittest.TestCase):
    def test_absent_opportunity_cannot_fabricate_savings_or_call(self):
        provider = CountingProvider()
        receipt = routing.decide(state(), provider)
        self.assertEqual(provider.calls, 0)
        self.assertNotEqual(receipt["admission"]["decision"], "CALL_REFLEX")
        value = receipt["value_of_call"]
        self.assertFalse(any(value.get("max_possible_saving", {}).values()))
        self.assertNotEqual(receipt.get("evaluation_mode"), "SYNTHETIC_NON_EXECUTABLE")

    def test_explicit_synthetic_evaluation_is_non_executable(self):
        raw = state()
        receipt = routing.decide(copy.deepcopy(raw), routing.FixtureReflexProvider(answers()), synthetic=True)
        self.assertEqual(receipt["evaluation_mode"], "SYNTHETIC_NON_EXECUTABLE")
        self.assertNotEqual(receipt["host_execution"]["status"], "EXECUTED")

    def test_synthetic_state_cannot_grant_production_authority(self):
        raw = state()
        raw["evaluation_mode"] = "SYNTHETIC_NON_EXECUTABLE"
        provider = CountingProvider()
        try:
            receipt = routing.decide(raw, provider)
        except ValueError:
            self.assertEqual(provider.calls, 0)
            return
        self.assertEqual(provider.calls, 0)
        self.assertNotEqual(receipt["host_execution"]["status"], "EXECUTED")


if __name__ == "__main__":
    unittest.main()
