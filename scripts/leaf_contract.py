"""Parse a deliberately restricted YAML subset, then enforce the leaf role contract."""
import json
import re

READ_TOOLS = frozenset(("read", "search", "web/fetch"))
ROLE_TOOLS = {
    "margos-scout": READ_TOOLS,
    "margos-critic": READ_TOOLS,
    "margos-worker": frozenset(("read", "search", "edit", "execute")),
    "margos-verifier": frozenset(("read", "search", "execute")),
}


def parse_leaf_frontmatter(source):
    """Accept only unambiguous, valid YAML scalars and a literal flow list."""
    header = re.match(r"\A---\n(.*?)\n---(?:\n|\Z)", source, re.S)
    if not header:
        raise ValueError("missing frontmatter")
    fields = {}
    for line in header[1].splitlines():
        match = re.fullmatch(r"([a-z-]+): (\S.*)", line)
        if not match or match[1] in fields:
            raise ValueError("expected unique, single-line leaf fields")
        fields[match[1]] = match[2]
    if set(fields) != {"name", "description", "model", "tools", "user-invocable"}:
        raise ValueError("unexpected or missing leaf fields")
    if not re.fullmatch(r"margos-[a-z]+", fields["name"]) or fields["model"] != "auto":
        raise ValueError("invalid name/model scalar")
    if fields["user-invocable"] not in {"true", "false"}:
        raise ValueError("expected literal boolean")
    # JSON-quoted strings are a conservative YAML double-quoted subset. Plain
    # scalars (e.g. 'bad: value'), tags, aliases, comments and multiline values
    # are deliberately outside this AET contract; never claim arbitrary YAML support.
    if not fields["description"].startswith('"'):
        raise ValueError("description must use a JSON-quoted YAML string")
    try:
        description = json.loads(fields["description"])
    except ValueError as exc:
        raise ValueError("invalid quoted YAML description") from exc
    if (not isinstance(description, str) or not description.strip() or
            any(ord(ch) < 32 or 0x7f <= ord(ch) <= 0x9f or 0xd800 <= ord(ch) <= 0xdfff for ch in description)):
        raise ValueError("invalid description scalar")
    tools = re.fullmatch(r"\[([a-z/]+(?:, *[a-z/]+)*)\]", fields["tools"])
    if not tools:
        raise ValueError("expected a literal list of tool names")
    return {**fields, "description": description,
            "tools": [name.strip() for name in tools[1].split(",")],
            "user-invocable": fields["user-invocable"] == "true"}


def validate_leaf(role, source):
    fields = parse_leaf_frontmatter(source)
    if role not in ROLE_TOOLS or fields["name"] != role or fields["user-invocable"]:
        raise ValueError("expected hidden leaf with matching name and host-owned model")
    names = fields["tools"]
    if len(names) != len(set(names)) or set(names) != ROLE_TOOLS[role]:
        raise ValueError("tools differ from approved role contract")
