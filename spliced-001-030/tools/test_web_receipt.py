import subprocess
import sys
import unittest
from pathlib import Path

from web_receipt import format_receipt


class WebReceiptTest(unittest.TestCase):
    def test_search_order_and_passages(self):
        raw = ("Sources:\n- [First](https://example.org/a#1#2) — first match\n"
               "- [Second](https://example.org/b#/route) — second\n"
               "- [First again](https://example.org/a#4) — duplicate document")
        reply = format_receipt("web_search", raw)
        self.assertLess(reply.index("https://example.org/a"), reply.index("https://example.org/b#/route"))
        self.assertEqual(reply.count("https://example.org/a"), 1)
        cli = [sys.executable, str(Path(__file__).with_name("web_receipt.py")), "web_search"]
        self.assertEqual(subprocess.check_output(cli, input=raw, text=True).rstrip("\n"), reply)

    def test_adjacent_provider_separator(self):
        raw = ("Title A (https://example.org/a)\nSnippet" + "-" * 80
               + "\nTitle B (https://example.org/b)\nSnippet")
        self.assertIn("[Title B](https://example.org/b)", format_receipt("web_search", raw))

    def test_html_uses_final_url_and_prior_query(self):
        body = "<html><head><title>Studies</title></head><body>"
        body += "".join(f'<a href="paper-{i}">Unrelated {i}</a>' for i in range(70))
        body += '<a href="selected paper">Zebra tracking</a><script>secret text</script></body></html>'
        args = dict(url="https://example.net/", final_url="https://example.org/dir/", status=200, html=True)
        reply = format_receipt("web_fetch", body, query="zebra tracking", **args)
        self.assertIn("https://example.org/dir/selected%20paper", reply)
        self.assertIn("https://example.org/dir/paper-0", reply)
        self.assertNotIn("https://example.org/dir/paper-40", reply)
        self.assertNotIn("secret text", reply)

    def test_errors_redirects_and_empty_search(self):
        failure = "Error: transport closed"
        self.assertEqual(format_receipt("web_fetch", failure), failure)
        self.assertEqual(format_receipt("web_search", "No results found."), "No results found.")
        reply = format_receipt("web_fetch", "Fetched https://example.org/dir/ (HTTP 404)\n\n"
                               "[Mirror](../a.pdf)", url="https://original.example/")
        self.assertIn("(HTTP 404)", reply)
        self.assertIn("[Mirror](https://example.org/a.pdf)", reply)


if __name__ == "__main__":
    unittest.main()
