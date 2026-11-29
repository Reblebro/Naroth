"""Isolated tests of the website host; no network, real model, or owner chat."""
import json
import unittest
from unittest.mock import patch
import collaboration_room as room


class WebsiteSmoke(unittest.TestCase):
    def test_chat_document(self):
        page = room.chat_document('test-token', classic=True).decode()
        self.assertIn('id="chat-form"', page)
        self.assertIn('id="messages"', page)
        self.assertIn('id="model"', page)
        self.assertIn('test-token', page)

    def test_sandbox_host(self):
        page = room.frontend_host('a'*64, 'live', 0).decode()
        self.assertIn('sandbox="allow-scripts"', page)
        self.assertNotIn('allow-same-origin', page)
        self.assertIn('href="/chat"', page)

    def test_theme_reject_external(self):
        data = {'format':'seth-chat-theme-v1','revision':'test','css':'@import "https://example.org/x";'}
        with self.assertRaises(ValueError):
            room.validate_chat_theme(json.dumps(data).encode())

    def test_frontend_reject_script_escape(self):
        data = {'format':'seth-frontend-v1','revision':'test','css':'body {color: white}', 'script':'</script>'}
        with self.assertRaises(ValueError):
            room.validate_frontend(json.dumps(data).encode())

    def test_invalid_model(self):
        chat = room.LocalChat()
        with self.assertRaises(ValueError):
            chat.submit('not installed', 'hello')
        self.assertFalse(chat.busy)

    def test_fixture_response(self):
        chat = room.LocalChat()
        model = 'fixture-model'
        chat.models = [model]
        chat.reachable = True
        chat.busy = True
        chat.model = model
        obj = {'message':{'content':'fixture reply'},'prompt_eval_count':4,'eval_count':2,'done':True}
        with patch.object(room, 'ollama_json', return_value=obj):
            chat._generate(model, [{'role':'user','content':'fixture question'}])
        self.assertFalse(chat.busy)
        self.assertEqual(chat.messages[-1]['content'], 'fixture reply')

if __name__ == '__main__':
    unittest.main()
