import json
import re
import unittest
from pathlib import Path
from scripts.leaf_contract import validate_leaf
ROOT=Path(__file__).resolve().parents[1]
MARGOS=ROOT/'skills/margos'
COPILOT=ROOT/'com.github.copilot/agents'

class MargosHostAdapterTests(unittest.TestCase):
    def test_root_policy_is_provider_agnostic_and_three_layered(self):
        text=(MARGOS/'SKILL.md').read_text(encoding='utf-8').lower()
        policy = '\n'.join(line for line in text.splitlines() if 'references/host-claude.md' not in line)
        for signal in ('gpt-','claude','anthropic','gemini','typesafe','jev'): self.assertNotIn(signal,policy)
        self.assertIn('three layers',text)
        self.assertIn('policy always outranks reflex',text)
        self.assertIn('host-native',text)

    def test_compute_tiers_roles_and_evidence_escalation(self):
        text=(MARGOS/'references/model-routing.md').read_text(encoding='utf-8')
        for token in ('ECONOMY_READ','BALANCED_EXEC','FRONTIER_REASONING','INDEPENDENT_CRITIC'): self.assertIn(token,text)
        self.assertIn('role, not a compute tier',text.lower())
        self.assertIn('failed verification',text.lower())
        self.assertIn('Do not escalate merely because',text)

    def test_decision_model_separates_disposition_from_coordination(self):
        text=(MARGOS/'references/decision-model.md').read_text(encoding='utf-8')
        for token in ('DIRECT','TRANSFER','DELEGATED','SERIALIZED','PROCEED','FALLBACK_DIRECT','HALT'): self.assertIn(token,text)

    def test_typed_contract_files_exist_and_parse(self):
        for name in ('routing-state-v1.schema.json','reflex-request-v1.schema.json','reflex-result-v1.schema.json','route-decision-v1.schema.json','route-receipt-v1.schema.json'):
            self.assertIsInstance(json.loads((MARGOS/'schemas'/name).read_text(encoding='utf-8')),dict)
        for name in ('question-set-v1.json','threshold-policy-v1.json'):
            self.assertIsInstance(json.loads((MARGOS/'contracts'/name).read_text(encoding='utf-8')),dict)
        self.assertTrue((MARGOS/'scripts/margos_decide.py').is_file())
        self.assertTrue((MARGOS/'scripts/margos_reflex_jev.py').is_file())
        self.assertTrue((MARGOS/'references/reflex-provider.md').is_file())

    def test_host_references_preserve_evidence_boundary(self):
        codex=(MARGOS/'references/host-codex.md').read_text(encoding='utf-8').lower()
        copilot=(MARGOS/'references/host-copilot.md').read_text(encoding='utf-8').lower()
        boundary=(MARGOS/'references/host-boundaries.md').read_text(encoding='utf-8').lower()
        self.assertIn('native subagent',codex); self.assertIn('mcp server',codex)
        self.assertIn('com.github.copilot/agents',copilot); self.assertIn('model: auto',copilot)
        self.assertIn('reflex output is never host-capability evidence',boundary)

    def test_copilot_agents_are_hidden_auto_model_leaf_agents(self):
        paths=sorted(COPILOT.glob('*.agent.md'))
        self.assertEqual({p.name for p in paths},{'margos-scout.agent.md','margos-worker.agent.md','margos-verifier.agent.md','margos-critic.agent.md'})
        for p in paths:
            role = p.name.removesuffix(".agent.md")
            source = p.read_text(encoding="utf-8")
            validate_leaf(role, source)
            for tool in ("agent", "task", "agent/runSubagent", "*", "server/*", "read"):
                with self.subTest(role=role, extra=tool), self.assertRaises(ValueError):
                    validate_leaf(role, source.replace("tools: [", f"tools: [{tool}, "))

    def test_leaf_rejects_write_drift_and_overrides(self):
        for role in ("margos-scout", "margos-critic", "margos-verifier"):
            source = (COPILOT / (role + ".agent.md")).read_text(encoding="utf-8")
            for extra in ("edit", "execute"):
                with self.subTest(role=role, extra=extra), self.assertRaises(ValueError):
                    validate_leaf(role, source.replace("tools: [", f"tools: [{extra}, "))
            for override in ("tools: [edit]", "model: any", "hooks: {}", "agents: [worker]", "<<: *defaults"):
                with self.subTest(override=override), self.assertRaises(ValueError):
                    validate_leaf(role, source.replace("model: auto", "model: auto\n" + override))

    def test_leaf_requires_valid_quoted_yaml_before_tool_policy(self):
        source = (COPILOT / "margos-scout.agent.md").read_text(encoding="utf-8")
        for bad in ("plain: invalid", '"unterminated', '"safe" # comment', '"bad\\q"',
                    "[list]", "false", '"bad\\u0000"'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_leaf("margos-scout", re.sub(r"^description: .+$", lambda _: "description: " + bad,
                                                      source, flags=re.M))
        validate_leaf("margos-scout", re.sub(r"^description: .+$", lambda _: 'description: "Scout: bounded"',
                                             source, flags=re.M))

    def test_mcp_is_local_stdio_skills_server_only(self):
        doc=json.loads((ROOT/'profiles/portable-1.1/mcp.json').read_text(encoding='utf-8'))
        for server in doc['mcpServers'].values(): self.assertEqual(server['type'],'stdio')

if __name__=='__main__': unittest.main()
