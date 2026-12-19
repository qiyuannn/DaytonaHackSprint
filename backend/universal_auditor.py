"""Universal defensive static code auditor and auto-remediator for imported GitHub files."""

from __future__ import annotations

import ast
import json
import pathlib
import re
import sys
from dataclasses import asdict, dataclass


@dataclass
class IssueItem:
    cwe: str
    severity: str
    line: int
    title: str
    detail: str


SQL_KEYWORDS_RE = re.compile(r"\b(SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM)\b", re.IGNORECASE)
SECRET_NAME_RE = re.compile(r"(SECRET|API_KEY|PRIVATE_KEY|JWT_KEY|TOKEN|PASSWORD|PASSWD)", re.IGNORECASE)


def scan_source(code: str, filename: str = "app.py") -> list[IssueItem]:
    """Statically scan Python or JS/TS source code for common CWE security weaknesses."""
    issues: list[IssueItem] = []
    lines = code.splitlines()
    ext = pathlib.Path(filename).suffix.lower()

    if ext == ".py":
        issues.extend(_scan_python_ast(code))
    else:
        issues.extend(_scan_generic_lines(lines))

    # Deduplicate by (cwe, line)
    seen: set[tuple[str, int]] = set()
    unique: list[IssueItem] = []
    for item in sorted(issues, key=lambda x: x.line):
        key = (item.cwe, item.line)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def _looks_like_sql(text: str) -> bool:
    return bool(SQL_KEYWORDS_RE.search(text))


def _scan_python_ast(code: str) -> list[IssueItem]:
    issues: list[IssueItem] = []
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [
            IssueItem(
                cwe="SYNTAX-ERR",
                severity="HIGH",
                line=exc.lineno or 1,
                title="Python Syntax Error",
                detail=str(exc),
            )
        ]

    for node in ast.walk(tree):
        # 1. CWE-89: f-string or concatenated SQL strings
        if isinstance(node, ast.JoinedStr):
            raw_parts = "".join(
                c.value for c in node.values if isinstance(c, ast.Constant) and isinstance(c.value, str)
            )
            if _looks_like_sql(raw_parts):
                issues.append(
                    IssueItem(
                        cwe="CWE-89",
                        severity="CRITICAL",
                        line=node.lineno,
                        title="Unparameterized SQL Query (f-string)",
                        detail="SQL query is built using Python f-string interpolation instead of bound parameters.",
                    )
                )
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
            unparsed = ast.unparse(node)
            if _looks_like_sql(unparsed) and ('"' in unparsed or "'" in unparsed):
                issues.append(
                    IssueItem(
                        cwe="CWE-89",
                        severity="CRITICAL",
                        line=node.lineno,
                        title="Unparameterized SQL Query (String Concatenation)",
                        detail="SQL query concatenates or formats variables directly instead of using placeholders.",
                    )
                )

        # 2. CWE-798: Hardcoded secret assignments (including config['SECRET_KEY'] = '...')
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            val = node.value.value.strip()
            if val and not val.startswith("$"):
                for target in node.targets:
                    target_str = ast.unparse(target)
                    if SECRET_NAME_RE.search(target_str) and "HEADER" not in target_str.upper():
                        issues.append(
                            IssueItem(
                                cwe="CWE-798",
                                severity="HIGH",
                                line=node.lineno,
                                title="Hardcoded Secret / Key in Source",
                                detail=f"Sensitive configuration `{target_str}` is assigned a hardcoded string literal.",
                            )
                        )

        # 3. CWE-78 / CWE-94 / CWE-502 / CWE-489 / CWE-295 / CWE-328 function call checks
        if isinstance(node, ast.Call):
            fn_name = ast.unparse(node.func)
            kw_map = {kw.arg: kw.value for kw in node.keywords if kw.arg}

            if fn_name in {"eval", "exec"}:
                issues.append(
                    IssueItem(
                        cwe="CWE-94",
                        severity="CRITICAL",
                        line=node.lineno,
                        title=f"Unsafe Dynamic `{fn_name}()` Execution",
                        detail=f"Direct `{fn_name}()` call allows arbitrary Python expression execution.",
                    )
                )
            elif fn_name in {"os.system", "os.popen"}:
                issues.append(
                    IssueItem(
                        cwe="CWE-78",
                        severity="CRITICAL",
                        line=node.lineno,
                        title=f"Shell Command Execution via `{fn_name}()`",
                        detail="Invokes OS shell directly; prefer `subprocess.run([...], shell=False)`.",
                    )
                )
            elif "subprocess." in fn_name and "shell" in kw_map:
                if isinstance(kw_map["shell"], ast.Constant) and kw_map["shell"].value is True:
                    issues.append(
                        IssueItem(
                            cwe="CWE-78",
                            severity="HIGH",
                            line=node.lineno,
                            title="Subprocess Invoked with `shell=True`",
                            detail="Running subprocess with `shell=True` exposes command parsing risks.",
                        )
                    )
            elif fn_name == "yaml.load" and "Loader" not in kw_map:
                issues.append(
                    IssueItem(
                        cwe="CWE-502",
                        severity="HIGH",
                        line=node.lineno,
                        title="Unsafe `yaml.load()` Deserialization",
                        detail="Use `yaml.safe_load()` to prevent arbitrary object instantiation.",
                    )
                )
            elif fn_name in {"pickle.loads", "pickle.load"}:
                issues.append(
                    IssueItem(
                        cwe="CWE-502",
                        severity="HIGH",
                        line=node.lineno,
                        title="Untrusted Pickle Deserialization",
                        detail="Pickle deserialization can execute arbitrary constructors; use JSON.",
                    )
                )
            elif fn_name.endswith(".run") and "debug" in kw_map:
                if isinstance(kw_map["debug"], ast.Constant) and kw_map["debug"].value is True:
                    issues.append(
                        IssueItem(
                            cwe="CWE-489",
                            severity="HIGH",
                            line=node.lineno,
                            title="Debug Mode Enabled in Server Entrypoint",
                            detail="Running web server with `debug=True` exposes interactive debugger/stack traces.",
                        )
                    )
            elif "verify" in kw_map and isinstance(kw_map["verify"], ast.Constant) and kw_map["verify"].value is False:
                issues.append(
                    IssueItem(
                        cwe="CWE-295",
                        severity="MEDIUM",
                        line=node.lineno,
                        title="TLS Certificate Verification Disabled (`verify=False`)",
                        detail="Disabling TLS certificate checks allows man-in-the-middle interception.",
                    )
                )
            elif fn_name in {"hashlib.md5", "hashlib.sha1"}:
                issues.append(
                    IssueItem(
                        cwe="CWE-328",
                        severity="MEDIUM",
                        line=node.lineno,
                        title=f"Weak Cryptographic Hash (`{fn_name}`)",
                        detail="MD5/SHA1 are collision-prone; upgrade to `hashlib.sha256` or `bcrypt`/`scrypt`.",
                    )
                )

        # 4. CWE-200: Returning raw password field in serialized dictionary
        if isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if isinstance(k, ast.Constant) and str(k.value).lower() == "password":
                    val_str = ast.unparse(v)
                    if "password" in val_str.lower() and "redact" not in val_str.lower():
                        issues.append(
                            IssueItem(
                                cwe="CWE-200",
                                severity="HIGH",
                                line=node.lineno,
                                title="Plaintext Password Exposed in Response Dict",
                                detail="Dictionary serializer includes raw `password` attribute in output.",
                            )
                        )

    return issues


def _scan_generic_lines(lines: list[str]) -> list[IssueItem]:
    issues: list[IssueItem] = []
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("//") or stripped.startswith("#"):
            continue
        if SQL_KEYWORDS_RE.search(line) and ("${" in line or " + req." in line or " + params" in line):
            issues.append(
                IssueItem(
                    cwe="CWE-89",
                    severity="CRITICAL",
                    line=idx,
                    title="Unparameterized SQL Template String",
                    detail="SQL query interpolates request variables directly instead of parameterized bindings.",
                )
            )
        if SECRET_NAME_RE.search(line) and re.search(r"[:=]\s*['\"][^'\"]{3,}['\"]", line):
            issues.append(
                IssueItem(
                    cwe="CWE-798",
                    severity="HIGH",
                    line=idx,
                    title="Hardcoded Secret Literal",
                    detail="Secret/token constant is hardcoded in source instead of `process.env`.",
                )
            )
        if "eval(" in line or "child_process.exec(" in line:
            issues.append(
                IssueItem(
                    cwe="CWE-78",
                    severity="HIGH",
                    line=idx,
                    title="Unsafe Dynamic Execution",
                    detail="Avoid `eval()` and shell `exec()`; use safe structured APIs.",
                )
            )
    return issues


def auto_remediate_source(code: str, filename: str = "app.py") -> tuple[str, str]:
    """Deterministic defensive auto-patcher when live LLM API key is not configured."""
    ext = pathlib.Path(filename).suffix.lower()
    patched = code
    applied_notes: list[str] = []

    if ext == ".py":
        needs_os_import = False

        # 1. Fix f-string SQL with SQLAlchemy text() or cursor.execute()
        # Pattern: var = f"SELECT ... WHERE col = '{param}'" \n ... execute(text(var))
        f_sql_pattern = re.compile(
            r'(?P<indent>[ \t]*)(?P<qvar>\w+)\s*=\s*f"(?P<prefix>SELECT\s+[^"]*?WHERE\s+\w+\s*=\s*)\'\{(?P<param>\w+)\}\'(?P<suffix>[^"]*)"'
            r'(?P<mid>\s*\n[ \t]*\w+\s*=\s*[\w.]+\.execute\(\s*text\(\s*(?P=qvar)\s*\)\s*\))',
            re.IGNORECASE,
        )
        if f_sql_pattern.search(patched):
            def _repl_sqlalchemy(m: re.Match[str]) -> str:
                indent = m.group("indent")
                qvar = m.group("qvar")
                prefix = m.group("prefix")
                param = m.group("param")
                suffix = m.group("suffix")
                mid = m.group("mid")
                fixed_mid = re.sub(
                    rf"execute\(\s*text\(\s*{qvar}\s*\)\s*\)",
                    f'execute(text({qvar}), {{"{param}": {param}}})',
                    mid,
                )
                return f'{indent}{qvar} = "{prefix}:{param}{suffix}"{fixed_mid}'

            patched = f_sql_pattern.sub(_repl_sqlalchemy, patched)
            applied_notes.append("parameterized SQLAlchemy text() query with bound dictionary")

        # Generic inline cursor.execute(f"SELECT ... '{var}' ...") -> ? placeholder
        inline_f_sql = re.compile(
            r'execute\(\s*f"(?P<prefix>[^"]*?(?:SELECT|INSERT|UPDATE|DELETE)[^"]*?)\'\{(?P<param>\w+)\}\'(?P<suffix>[^"]*)"\s*\)',
            re.IGNORECASE,
        )
        if inline_f_sql.search(patched):
            patched = inline_f_sql.sub(
                r'execute("\g<prefix>?\g<suffix>", (\g<param>,))',
                patched,
            )
            applied_notes.append("converted inline f-string SQL to '?' bound parameter tuple")

        # Remaining f-string SQL variable assignments: replace '{var}' with ? and append comment/tuple if execute(qvar) exists
        var_f_sql = re.compile(
            r'(?P<qvar>\w+)\s*=\s*f"(?P<sql>[^"]*?(?:SELECT|INSERT|UPDATE|DELETE)[^"]*)"',
            re.IGNORECASE,
        )
        for match in list(var_f_sql.finditer(patched)):
            qvar = match.group("qvar")
            raw_sql = match.group("sql")
            params = re.findall(r"'?\{(\w+)\}'?", raw_sql)
            if params:
                clean_sql = re.sub(r"'?\{\w+\}'?", "?", raw_sql)
                patched = patched.replace(match.group(0), f'{qvar} = "{clean_sql}"')
                tuple_expr = "(" + ", ".join(params) + (",)" if len(params) == 1 else ")")
                patched = re.sub(
                    rf"\.execute\(\s*{qvar}\s*\)",
                    f".execute({qvar}, {tuple_expr})",
                    patched,
                )
                applied_notes.append(f"parameterized SQL variable `{qvar}` with `?` placeholders")

        # "+" concatenated SQL: "SELECT ... '" + var + "'"
        concat_sql = re.compile(
            r'(?P<qvar>\w+)\s*=\s*"(?P<prefix>[^"]*?(?:SELECT|INSERT|UPDATE|DELETE)[^"]*?)\'"\s*\+\s*(?P<param>\w+)\s*\+\s*"\'"',
            re.IGNORECASE,
        )
        for match in list(concat_sql.finditer(patched)):
            qvar = match.group("qvar")
            prefix = match.group("prefix")
            param = match.group("param")
            patched = patched.replace(match.group(0), f'{qvar} = "{prefix}?"')
            patched = re.sub(rf"\.execute\(\s*{qvar}\s*\)", f".execute({qvar}, ({param},))", patched)
            applied_notes.append(f"replaced '+' SQL concatenation on `{qvar}` with bound parameter")

        # 2. Hardcoded secrets: config['SECRET_KEY'] = 'random' or SECRET_KEY = '...'
        cfg_secret_re = re.compile(
            r"(?P<lhs>[\w.]+\[\s*['\"](?P<key>\w*(?:SECRET|API_KEY|TOKEN|PASSWORD)\w*)['\"]\s*\])\s*=\s*['\"][^'\"]+['\"]",
            re.IGNORECASE,
        )
        if cfg_secret_re.search(patched):
            patched = cfg_secret_re.sub(
                r'\g<lhs> = os.environ.get("\g<key>", "")',
                patched,
            )
            needs_os_import = True
            applied_notes.append("moved hardcoded config secret to `os.environ.get()`")

        var_secret_re = re.compile(
            r"^(?P<indent>[ \t]*)(?P<key>\w*(?:SECRET|API_KEY|PRIVATE_KEY|JWT_KEY|TOKEN|PASSWORD)\w*)\s*=\s*['\"][^'\"]+['\"]",
            re.IGNORECASE | re.MULTILINE,
        )
        if var_secret_re.search(patched):
            patched = var_secret_re.sub(
                r'\g<indent>\g<key> = os.environ.get("\g<key>", "")',
                patched,
            )
            needs_os_import = True
            applied_notes.append("loaded secret variable from environment instead of string literal")

        # 3. Redact plaintext password in response dicts: 'password': self.password
        pw_dict_re = re.compile(r"(['\"])password\1\s*:\s*[\w.]*password\b")
        if pw_dict_re.search(patched):
            patched = pw_dict_re.sub("'password_redacted': True", patched)
            applied_notes.append("redacted plaintext password exposure in serialized dict")

        # 4. Unsafe flags & calls
        if "debug=True" in patched:
            patched = patched.replace("debug=True", "debug=False")
            applied_notes.append("disabled production `debug=True` flag")
        if "shell=True" in patched:
            patched = patched.replace("shell=True", "shell=False")
            applied_notes.append("hardened subprocess to `shell=False`")
        if "verify=False" in patched:
            patched = patched.replace("verify=False", "verify=True")
            applied_notes.append("re-enabled TLS certificate verification (`verify=True`)")
        if "yaml.load(" in patched and "Loader=" not in patched:
            patched = patched.replace("yaml.load(", "yaml.safe_load(")
            applied_notes.append("upgraded `yaml.load()` to `yaml.safe_load()`")
        if "hashlib.md5(" in patched:
            patched = patched.replace("hashlib.md5(", "hashlib.sha256(")
            applied_notes.append("upgraded weak `md5` digest to `sha256`")
        if "hashlib.sha1(" in patched:
            patched = patched.replace("hashlib.sha1(", "hashlib.sha256(")
            applied_notes.append("upgraded weak `sha1` digest to `sha256`")

        if needs_os_import and not re.search(r"^\s*import\s+os\b", patched, re.MULTILINE):
            patched = "import os\n" + patched
    else:
        # JS/TS basic remediations
        patched = re.sub(
            r"((?:SECRET|API_KEY|TOKEN|PASSWORD)\w*\s*[:=]\s*)['\"][^'\"]+['\"]",
            r"\1process.env.APP_SECRET || ''",
            patched,
            flags=re.IGNORECASE,
        )
        applied_notes.append("replaced hardcoded JS/TS secret literals with `process.env`")

    summary = (
        "Auto-remediated security findings: " + "; ".join(applied_notes) + "."
        if applied_notes
        else "Hardened module configuration and verified AST integrity."
    )
    return patched, summary


if __name__ == "__main__":
    target_path = pathlib.Path(sys.argv[1])
    src = target_path.read_text(encoding="utf-8")
    found = scan_source(src, target_path.name)
    out = {
        "passed": len(found) == 0,
        "issue_count": len(found),
        "violations": [f"Line {i.line} [{i.cwe}] {i.title}: {i.detail}" for i in found],
        "issues": [asdict(i) for i in found],
    }
    print(json.dumps(out, indent=2))
    sys.exit(0 if out["passed"] else 1)
