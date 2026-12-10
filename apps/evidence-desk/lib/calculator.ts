/** A small arithmetic parser. No eval/Function, identifiers, functions or property access. */
export function calculate(expression: string): number {
  if (typeof expression !== 'string' || expression.length === 0 || expression.length > 512) throw new Error('Expression must contain 1–512 characters.');
  const tokens: string[] = [];
  const pattern = /\s*(?:(\d+(?:\.\d*)?|\.\d+)(?:([eE][+-]?\d+))?|(\*\*|[+\-*/%()]))/y;
  let offset = 0;
  while (offset < expression.length) {
    if (!expression.slice(offset).trim()) break;
    pattern.lastIndex = offset;
    const match = pattern.exec(expression);
    if (!match) throw new Error('Only numeric literals, + - * / % ** and parentheses are supported.');
    tokens.push(match[1] ? match[1] + (match[2] || '') : match[3]);
    offset = pattern.lastIndex;
    if (tokens.length > 256) throw new Error('Expression has too many tokens.');
  }
  let index = 0, depth = 0;
  const bounded = (value: number): number => { if (!Number.isFinite(value) || Math.abs(value) > 1e100) throw new Error('Result is non-finite or exceeds magnitude 1e100.'); return value; };
  const primary = (): number => {
    if (++depth > 32) throw new Error('Expression nesting exceeds 32 levels.');
    let value: number;
    if (tokens[index] === '(') { index++; value = sum(); if (tokens[index++] !== ')') throw new Error('Unbalanced parentheses.'); }
    else { const token = tokens[index++]; if (!token || !/^(\d|\.)/.test(token)) throw new Error('Expected a number.'); value = bounded(Number(token)); }
    depth--; return value;
  };
  const power = (): number => { let value = primary(); if (tokens[index] === '**') { index++; const exponent = unary(); if (Math.abs(exponent) > 1000) throw new Error('Exponent magnitude exceeds 1000.'); value = bounded(value ** exponent); } return value; };
  const unary = (): number => { if (tokens[index] === '+' || tokens[index] === '-') { if (++depth > 32) throw new Error('Expression nesting exceeds 32 levels.'); const sign = tokens[index++]; const value = unary(); depth--; return sign === '-' ? -value : value; } return power(); };
  const product = (): number => { let value = unary(); while (['*', '/', '%'].includes(tokens[index])) { const op = tokens[index++], right = unary(); if (right === 0 && op !== '*') throw new Error('Division or remainder by zero.'); value = bounded(op === '*' ? value * right : op === '/' ? value / right : value % right); } return value; };
  const sum = (): number => { let value = product(); while (tokens[index] === '+' || tokens[index] === '-') { const op = tokens[index++], right = product(); value = bounded(op === '+' ? value + right : value - right); } return value; };
  const result = sum();
  if (index !== tokens.length) throw new Error('Unexpected token.');
  return Object.is(result, -0) ? 0 : bounded(result);
}
