"""The parser of every request body (REST_FRAMEWORK in the base settings).

REST_FRAMEWORK loads it while `rest_framework.views` is importing, so this module must not import
`rest_framework.views`.
"""

from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser


class SafeJSONParser(JSONParser):
    """Answers 400 to JSON with more levels than Python can read, which is otherwise a server
    error that anyone can cause at the login."""

    def parse(self, stream, media_type=None, parser_context=None):
        try:
            return super().parse(stream, media_type, parser_context)
        except RecursionError:
            raise ParseError("JSON parse error - nested too deeply.") from None
