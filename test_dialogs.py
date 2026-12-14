from pathlib import Path
import unittest
from unittest.mock import patch

import updates


class Notes(unittest.TestCase):
    def test_previous_release(self):
        source = Path('tests/release-1.1.0.md').read_text()
        with patch.object(updates, 'release', return_value={'tag_name':'v1.1.0', 'body':source}):
            text = updates.release_notes('1.1.0')
        self.assertGreater(len(text),650)
        for marker in ('#','**','sudo apt','Upgrade or install','`'):
            self.assertNotIn(marker,text)
        self.assertEqual(text.count('• '),4)
        self.assertTrue(text.endswith('30 seconds.'))

    def test_notes_display(self):
        text = updates.format_notes('# AdGuard VPN Manager 1.2.3\r\n- **Use** `avm`\n* [Help](https://example.org)\n## Installation\nno')
        self.assertEqual(text,'• Use avm\n\n• Help')

    def test_bounded(self):
        self.assertEqual(updates.format_notes(None or ''),'')
        text = updates.format_notes('An entire paragraph\n'+'a'*6001)
        self.assertIn('An entire paragraph',text)
        self.assertNotIn('aaaa',text)
        self.assertIn('full release notes',text)
        self.assertLessEqual(len(updates.format_notes('text\n'*8000).split('\n\n')),33)

    def test_invalid_release(self):
        with patch.object(updates,'release',return_value={'tag_name':'v1.2.3','body':['wrong']}):
            with self.assertRaises(ValueError):
                updates.release_notes('1.2.3')
