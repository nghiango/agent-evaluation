"""Trusted data-only verifier. Never import, compile to bytecode or eval a submission."""
import ast
import json
import operator
import sys


def calculate(node, inputs):
    if isinstance(node, ast.Name):
        return inputs[node.id]
    if isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) <= 10000:
        return node.value
    if isinstance(node, ast.IfExp):
        branch = node.body if calculate(node.test, inputs) else node.orelse
        return calculate(branch, inputs)
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        op = {ast.GtE: operator.ge, ast.Gt: operator.gt, ast.Lt: operator.lt,
              ast.LtE: operator.le, ast.Eq: operator.eq}[type(node.ops[0])]
        return op(calculate(node.left, inputs), calculate(node.comparators[0], inputs))
    if isinstance(node, ast.BinOp):
        op = {ast.Mult: operator.mul, ast.FloorDiv: operator.floordiv,
              ast.Add: operator.add, ast.Sub: operator.sub}[type(node.op)]
        return op(calculate(node.left, inputs), calculate(node.right, inputs))
    raise ValueError("unsupported expression")


def check(source, mode):
    if len(source) > 1024:
        return False
    tree = ast.parse(source)
    fn, = tree.body
    if not isinstance(fn, ast.FunctionDef) or fn.decorator_list or fn.name != 'total':
        return False
    if ast.unparse(fn.args) != 'cents, count' or fn.returns or getattr(fn, 'type_params', []):
        return False
    statement, = fn.body
    if not isinstance(statement, ast.Return):
        return False
    if mode == 'style':
        return source.endswith('\n') and all(line.rstrip()==line and len(line)<=88
                                             for line in source.splitlines()) and all(
            isinstance(n, (ast.IfExp, ast.Compare, ast.BinOp, ast.Name, ast.Constant,
                           ast.Load, ast.Mult, ast.FloorDiv, ast.Add, ast.Sub, ast.GtE,
                           ast.Gt, ast.Lt, ast.LtE, ast.Eq)) and
            (not isinstance(n, ast.Constant) or type(n.value) is int)
            for n in ast.walk(statement.value))
    for cents in (0, 1, 7, 101, 12345):
        for count in (0, 1, 9, 10, 11, 25):
            actual = calculate(statement.value, dict(cents=cents, count=count))
            expected = cents * count * (90 if count >= 10 else 100) // 100
            if type(actual) is not int or actual != expected:
                return False
    return True


mode = sys.argv[1]
if mode not in ('style', 'behavior'):
    sys.exit(2)
files = json.load(sys.stdin)
try:
    passed = check(files['price.py'], mode)
except (SyntaxError, ValueError, KeyError, ArithmeticError, RecursionError):
    passed = False
print('PASS' if passed else 'FAIL')
sys.exit(0 if passed else 1)
