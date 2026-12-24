import json, sys, unittest
from unittest.mock import patch
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCRIPTS=ROOT/'skills/margos/scripts'
sys.path.insert(0,str(SCRIPTS))
import margos_decide as core
import margos_reflex_jev as jev
import margos_verification as verification

def state(**updates):
    value={
      'task':{'objective':'inspect parser','task_kind':'RESEARCH','mutation_kind':'READ_ONLY','requested_outcome':'report','verification_obligation':'evidence-backed answer'},
      'host':{'host_id':'private-host-name','subagents_proven':True,'per_child_model_control_proven':True,'reasoning_control_proven':True,'concurrency_proven':True,'isolation_proven':True,'available_compute_classes':['ECONOMY_READ','BALANCED_EXEC','FRONTIER_REASONING']},
      'authority':{'explicit_model_provider_constraint':'SECRET-PROVIDER/MODEL','remote_write_authorized':False,'destructive_or_production_authorized':False,'unresolved_external_effect':False},
      'work_shape':{'obligation_count':2,'overlapping_write_scopes':False,'shared_state':False,'parallel_safe':True},
      'evidence':{'verification_failed':False,'conflicting_sources':False,'unresolved_ambiguity':False,'cross_system_impact':False,'high_impact_correctness_or_security':False},
      'budget':{'max_children':2,'max_escalations':1,'cost_class':'NORMAL','latency_class':'NORMAL'},
    }
    for section,patch in updates.items(): value[section].update(patch)
    return value

def calibration_binding(model='jev-1.13.0'):
    return {
      'version':jev.CALIBRATION_BINDING_VERSION,
      'provider':'typesafe-jev',
      'model':model,
      'question_set_sha256':core.question_set_sha256(),
      'threshold_policy_sha256':core.threshold_policy_sha256(),
      'projection_version':jev.ROUTING_PROJECTION_VERSION,
      'corpus_sha256':'a'*64,
      'evaluation_status':'PASSED',
    }

def fake_response(payload):
    q=payload['questions']
    answers={}
    if 'coordination_preference' in q:
        opts=list(q['coordination_preference']['criteria'])
        answers['coordination_preference']={'choice':'TRANSFER' if 'TRANSFER' in opts else opts[0],'probabilities':{x:(.82 if x==('TRANSFER' if 'TRANSFER' in opts else opts[0]) else .18/(len(opts)-1)) for x in opts}}
    if 'compute_preference' in q:
        opts=list(q['compute_preference']['criteria'])
        pick='ECONOMY_READ' if 'ECONOMY_READ' in opts else opts[0]
        answers['compute_preference']={'choice':pick,'probabilities':{x:(.84 if x==pick else .16/(len(opts)-1)) for x in opts}}
    answers['task_ambiguity']={'score':0.1,'probabilities':{'0':.86,'1':.08,'2':.04,'3':.02}}
    answers['verification_risk']={'score':0.1,'probabilities':{'0':.88,'1':.07,'2':.03,'3':.02}}
    answers['needs_escalation']={'noul':.08}
    answers['needs_independent_critic']={'noul':.07}
    answers['transfer_sufficient']={'noul':.91}
    return {'model':'jev-1.13.0','answers':answers,'usage':{'input_tokens':321,'output_tokens':42}}

class JevAdapterTests(unittest.TestCase):
    def test_verification_payload_is_one_batched_noul_request(self):
        request = verification.build_verification_request(__import__('benchmark_margos_jev_verification').opportunity())
        questions = verification.verification_questions(len(request['candidates']))
        payload = jev.build_jev_payload(request, questions, 'jev-latest')
        self.assertEqual(len(payload['questions']), len(request['candidates']))
        self.assertTrue(all(item['type'] == 'noul' for item in payload['questions'].values()))
        self.assertTrue(all(f'`candidates[{index}]`' in questions[index]['instructions'] for index in range(len(questions))))
        self.assertNotIn('coordination_preference', json.dumps(payload))
        self.assertNotIn('route_', json.dumps(payload))
        self.assertNotIn('private-host', json.dumps(payload))

    def test_verification_adapter_maps_candidate_answers_and_fingerprint(self):
        request = verification.build_verification_request(__import__('benchmark_margos_jev_verification').opportunity())
        questions = verification.verification_questions(len(request['candidates']))
        calls = []
        def transport(base, key, payload, timeout):
            calls.append(payload)
            return {'model': 'jev-1.13.0', 'answers': {question['id']: {'noul': 0.8 - index * 0.1} for index, question in enumerate(questions)}}
        provider = jev.JevReflexProvider(api_key='test-key', model='jev-latest', transport=transport)
        result = provider.evaluate(request, questions)
        scores = verification.validate_verification_result(result, __import__('benchmark_margos_jev_verification').opportunity())
        self.assertEqual(len(calls), 1)
        self.assertEqual(set(scores), {'upstream-contract', 'deployment-drift', 'adapter-capability'})
        self.assertEqual(result['provider']['response_model'], 'jev-1.13.0')
        self.assertEqual(result['provider']['projection_version'], verification.PROJECTION_VERSION)
        self.assertEqual(result['question_set_sha256'], verification.question_set_sha256())
        provider.close()

    def test_model_list_accepts_typesafe_name_shape(self):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({
                    'models': [
                        {'name': 'jev-latest', 'description': 'latest'},
                        {'name': 'jev-preview', 'description': 'preview'},
                    ]
                }).encode()

        with patch.object(jev.urllib.request, 'urlopen', return_value=Response()):
            self.assertEqual(
                jev.resolve_available_models(api_key='test-key'),
                ['jev-latest', 'jev-preview'],
            )

    def test_projection_minimizes_host_and_constraint_identity(self):
        pre=core.policy_pre_evaluate(state(), synthetic=True)
        projected=jev.project_reflex_state(core.build_reflex_request(pre))
        encoded=json.dumps(projected)
        self.assertNotIn('private-host-name',encoded)
        self.assertNotIn('SECRET-PROVIDER/MODEL',encoded)
        self.assertTrue(projected['authority']['explicit_model_provider_constraint_present'])

    def test_payload_uses_only_policy_admissible_choices(self):
        pre=core.policy_pre_evaluate(state(work_shape={'overlapping_write_scopes':True}), synthetic=True)
        payload=jev.build_jev_payload(core.build_reflex_request(pre),core.QUESTION_SET)
        self.assertNotIn('DELEGATED',payload['questions']['coordination_preference']['criteria'])

    def test_routing_questions_reference_explicit_state_paths(self):
        pre=core.policy_pre_evaluate(state(), synthetic=True)
        payload=jev.build_jev_payload(core.build_reflex_request(pre),core.QUESTION_SET)
        self.assertIn('`task.',payload['questions']['coordination_preference']['instructions'])
        self.assertIn('`admissible.compute`',payload['questions']['compute_preference']['instructions'])
        self.assertIn('`task.verification_obligation`',payload['questions']['verification_risk']['instructions'])
        self.assertNotIn('`state.', json.dumps(payload['questions']))

    def test_context_questions_use_paths_relative_to_state(self):
        request = {
            "schema_version": jev.CONTEXT_REQUEST_VERSION,
            "task": {"objective": "inspect parser", "verification_obligation": "cite evidence"},
            "candidates": [{
                "item_id": "local-id",
                "kind": "SOURCE",
                "source": {"tool": "read_file", "locator": "parser.py"},
            }],
            "question_set_sha256": "a" * 64,
        }
        questions = json.loads(
            (ROOT / "skills/margos/contracts/context-question-set-v2.json").read_text()
        )["questions"]
        payload = jev.build_jev_payload(request, tuple(questions), "jev-latest")
        encoded = json.dumps(payload)
        self.assertIn("candidates[0]", encoded)
        self.assertIn("`task`", encoded)
        self.assertNotIn("state.candidates", encoded)

    def test_policy_restricted_jev_result_still_validates(self):
        pre=core.policy_pre_evaluate(state(work_shape={'overlapping_write_scopes':True}), synthetic=True)
        provider=jev.JevReflexProvider(api_key='test-key',transport=lambda b,k,p,t: fake_response(p))
        result=provider.evaluate(core.build_reflex_request(pre),core.QUESTION_SET)
        validated=core.validate_reflex_result(result,pre)
        self.assertEqual(validated['answers']['coordination_preference']['probabilities']['DELEGATED'],0.0)
        self.assertNotEqual(validated['answers']['coordination_preference']['value'],'DELEGATED')

    def test_adapter_maps_choice_score_and_noul(self):
        seen={}
        def transport(base,key,payload,timeout):
            seen.update({'base':base,'key':key,'payload':payload,'timeout':timeout})
            return fake_response(payload)
        pre=core.policy_pre_evaluate(state(), synthetic=True)
        provider=jev.JevReflexProvider(api_key='test-key',transport=transport)
        result=provider.evaluate(core.build_reflex_request(pre),core.QUESTION_SET)
        validated=core.validate_reflex_result(result,pre)
        self.assertEqual(validated['provider']['kind'],'typesafe-jev')
        self.assertEqual(validated['answers']['coordination_preference']['value'],'TRANSFER')
        self.assertEqual(validated['answers']['task_ambiguity']['value'],'LOW')
        self.assertAlmostEqual(validated['answers']['needs_escalation']['probability'],.08)
        self.assertEqual(seen['base'],'https://api.typesafe.ai')
        self.assertEqual(seen['key'],'test-key')

    def test_pinned_matching_calibration_binding_is_recognized(self):
        pre=core.policy_pre_evaluate(state(), synthetic=True)
        provider=jev.JevReflexProvider(
            api_key='test-key',
            model='jev-1.13.0',
            calibration_binding=calibration_binding(),
            transport=lambda b,k,p,t: fake_response(p),
        )
        result=provider.evaluate(core.build_reflex_request(pre),core.QUESTION_SET)
        self.assertEqual(result['provider']['calibration_status'],'CALIBRATED_FOR_FROZEN_SUITE')
        self.assertEqual(result['provider']['projection_version'],jev.ROUTING_PROJECTION_VERSION)
        self.assertIn('calibration_binding_sha256',result['provider'])

    def test_alias_response_can_bind_to_versioned_pinned_model(self):
        pre=core.policy_pre_evaluate(state(), synthetic=True)
        binding=calibration_binding('jev-1.13.0')
        provider=jev.JevReflexProvider(
            api_key='test-key',
            model='jev-latest',
            calibration_binding=binding,
            transport=lambda b,k,p,t: {**fake_response(p), 'model':'jev-1.13.0'},
        )
        result=provider.evaluate(core.build_reflex_request(pre),core.QUESTION_SET)
        self.assertEqual(result['provider']['calibration_status'],'CALIBRATED_FOR_FROZEN_SUITE')
        self.assertEqual(result['provider']['response_model'],'jev-1.13.0')

    def test_alias_or_changed_binding_is_stale(self):
        pre=core.policy_pre_evaluate(state(), synthetic=True)
        binding=calibration_binding('jev-latest')
        provider=jev.JevReflexProvider(
            api_key='test-key',
            model='jev-latest',
            calibration_binding=binding,
            transport=lambda b,k,p,t: fake_response(p),
        )
        result=provider.evaluate(core.build_reflex_request(pre),core.QUESTION_SET)
        self.assertEqual(result['provider']['calibration_status'],'STALE')

    def test_missing_key_falls_back_without_network(self):
        called=False
        def transport(*args):
            nonlocal called; called=True
            raise AssertionError('network should not run')
        provider=jev.JevReflexProvider(api_key='',transport=transport)
        provider.synthetic_fixture=True
        receipt=core.decide(state(),provider, synthetic=True)
        self.assertFalse(called)
        self.assertEqual(receipt['provider']['status'],'NOT_CONFIGURED')
        self.assertEqual(receipt['selected']['coordination'],'DIRECT')
        self.assertTrue(receipt['selected']['abstained'])

    def test_transport_error_is_bounded(self):
        def transport(*args):
            raise jev.JevAdapterError('synthetic failure')
        provider=jev.JevReflexProvider(api_key='test-key',transport=transport)
        provider.synthetic_fixture=True
        receipt=core.decide(state(),provider, synthetic=True)
        self.assertEqual(receipt['provider']['kind'],'typesafe-jev')
        self.assertEqual(receipt['provider']['status'],'ERROR')
        self.assertEqual(receipt['selected']['coordination'],'DIRECT')

    def test_malformed_distribution_is_retried_and_telemetried(self):
        calls = 0
        def transport(base, key, payload, timeout):
            nonlocal calls
            calls += 1
            if calls == 1:
                response = fake_response(payload)
                response['answers']['verification_risk']['probabilities']['0'] = 0.99
                return response
            return fake_response(payload)

        pre = core.policy_pre_evaluate(state(), synthetic=True)
        provider = jev.JevReflexProvider(
            api_key='test-key',
            max_attempts=2,
            transport=transport,
        )
        result = provider.evaluate(core.build_reflex_request(pre), core.QUESTION_SET)
        self.assertEqual(calls, 2)
        self.assertEqual(result['provider']['status'], 'AVAILABLE')
        self.assertEqual(result['provider']['network_request_count'], 2)
        self.assertEqual(result['provider']['retry_count'], 1)
        self.assertIn('invalid distribution for verification_risk', result['provider']['retry_errors'][0])

    def test_reflex_assisted_decision_preserves_user_constraint(self):
        provider=jev.JevReflexProvider(api_key='test-key',transport=lambda b,k,p,t: fake_response(p))
        provider.synthetic_fixture=True
        receipt=core.decide(state(),provider, synthetic=True)
        self.assertEqual(receipt['selected']['coordination'],'TRANSFER')
        self.assertEqual(receipt['selected']['compute'],'ECONOMY_READ')
        self.assertEqual(receipt['selected']['role'],'SCOUT')
        self.assertEqual(receipt['selected']['model_provider_constraint'],'SECRET-PROVIDER/MODEL')
        self.assertEqual(receipt['host_execution']['status'],'PENDING')

if __name__=='__main__': unittest.main()
