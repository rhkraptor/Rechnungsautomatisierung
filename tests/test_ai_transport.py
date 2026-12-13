"""Offline AI transport safety; never call a model or initialize a budget."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from build_ai_transport import prepare,validate_refinement_request
from refine_invoice import build_poc_payload
from extract_invoice import Blocked


class TransportTests(unittest.TestCase):
    def config(self):return {'di_endpoint':'https://synthetic.cognitiveservices.azure.com',
        'llm_endpoint':'https://synthetic.openai.azure.com','deployment':'synthetic-deployment'}
    def test_connector_is_one_fixed_https_route_and_key_is_only_a_secure_connection_parameter(self):
        result=prepare(self.config());api=result['api_definition']
        self.assertEqual(api['schemes'],['https'])
        self.assertEqual(set(api['paths']),{'/openai/v1/chat/completions'})
        self.assertEqual(set(api['paths']['/openai/v1/chat/completions']),{'post'})
        self.assertEqual(api['securityDefinitions']['api_key'],{'type':'apiKey','in':'header','name':'api-key'})
        key=result['api_properties']['properties']['connectionParameters']['api_key']
        self.assertEqual(key['type'],'securestring')
        self.assertFalse(key['uiDefinition']['constraints']['clearText'])
        self.assertNotIn('defaultValue',key)
        self.assertNotIn('value',key)
    def test_guard_dependent_fragments_disable_retries_and_protect_connector_payloads(self):
        pieces=prepare(self.config())['fragments']
        for name,guard in (('DI_analyze','DI_reservation_verified'),('GPT_refine','GPT_reservation_verified')):
            value=pieces[name]
            self.assertEqual(value['runAfter'],{guard:['Succeeded']})
            self.assertEqual(value['inputs']['retryPolicy'],{'type':'none'})
            self.assertIn('secureData',value['runtimeConfiguration'])
        payload=pieces['GPT_refine']['inputs']['parameters']['body']
        self.assertEqual(payload['max_completion_tokens'],1024)
        self.assertNotIn('SubTotal',payload['response_format']['json_schema']['schema']['properties'])
    def test_redirect_targets_credentials_custom_paths_and_extra_config_keys_rejected(self):
        for key in ('di_endpoint','llm_endpoint'):
            for endpoint in ('http://synthetic.openai.azure.com','https://outside.example',
                             'https://user:pass@synthetic.openai.azure.com',
                             'https://synthetic.openai.azure.com/other','https://synthetic.openai.azure.com?secret=x'):
                with self.assertRaises(Blocked):prepare(dict(self.config(),**{key:endpoint}))
        with self.assertRaises(Blocked):prepare(dict(self.config(),api_key='synthetic'))
    def test_caps_roles_schema_and_ground_truth_injection_cannot_change_reviewed_request(self):
        payload=build_poc_payload('Synthetic invoice source','synthetic-deployment')
        self.assertTrue(validate_refinement_request(payload,'synthetic-deployment')['valid'])
        for key,value in (('max_completion_tokens',1025),('model','other'),('GroundTruth',{'answer':'private'})):
            modified=deepcopy(payload);modified[key]=value
            with self.assertRaises(Blocked):validate_refinement_request(modified,'synthetic-deployment')
        modified=deepcopy(payload);modified['messages'][0]['content']='Unreviewed prompt'
        with self.assertRaises(Blocked):validate_refinement_request(modified,'synthetic-deployment')


if __name__=='__main__':unittest.main()
