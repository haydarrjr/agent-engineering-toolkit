"""Validate AET's intentionally small, static subset of Copilot frontmatter."""
import re

READ_TOOLS = frozenset(("read", "search", "web/fetch"))
ROLE_TOOLS = {
    "margos-scout": READ_TOOLS,
    "margos-critic": READ_TOOLS,
    "margos-worker": frozenset(("read", "search", "edit", "execute")),
    "margos-verifier": frozenset(("read", "search", "execute")),
}


def validate_leaf(role, source):
    # Reject duplicate keys and unrecognized YAML constructs rather than
    # interpreting nested mappings, aliases or overlays as safe field values.
    header = re.match(r"\A---\n(.*?)\n---\n", source, re.S)
    if not header or role not in ROLE_TOOLS:
        raise ValueError("unknown leaf or missing frontmatter")
    fields = {}
    for line in header[1].splitlines():
        match = re.fullmatch(r"([a-z-]+): (\S.*)", line)
        if not match or match[1] in fields:
            raise ValueError("expected unique, single-line leaf fields")
        fields[match[1]] = match[2]
    if set(fields) != {"name", "description", "model", "tools", "user-invocable"}:
        raise ValueError("unexpected or missing leaf fields")
    if fields["name"] != role or fields["model"] != "auto" or fields["user-invocable"] != "false":
        raise ValueError("expected hidden leaf with matching name and host-owned model")
    if not re.fullmatch(r"[A-Za-z0-9][^\r\n]*", fields["description"]):
        raise ValueError("expected plain description")
    tools = re.fullmatch(r"\[([a-z/]+(?:, *[a-z/]+)*)\]", fields["tools"])
    if not tools:
        raise ValueError("expected a literal list of tool names")
    names = [name.strip() for name in tools[1].split(",")]
    if len(names) != len(set(names)) or set(names) != ROLE_TOOLS[role]:
        raise ValueError("tools differ from approved role contract")
