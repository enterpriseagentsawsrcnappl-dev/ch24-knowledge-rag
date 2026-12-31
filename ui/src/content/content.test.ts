import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { ACCEPTANCE, IMPLEMENTED, NOT_EXERCISED } from './about';
import { GLOSSARY } from './glossary';
import { LAYOUT, REQUEST_FLOW } from './codeExplainer';
import { QUIZ } from './quiz';
import { NOT_USED, TOOL_GROUPS } from './tools';

// Vitest runs from the ui folder, so the project root is its parent.
const PROJECT = `${resolve(process.cwd(), '..')}/`;
const read = (rel: string) => readFileSync(`${PROJECT}${rel}`, 'utf8');

describe('glossary', () => {
  it('has at least 12 terms, each with a term, a definition and a location', () => {
    expect(GLOSSARY.length).toBeGreaterThanOrEqual(12);
    for (const t of GLOSSARY) {
      expect(t.term.trim()).not.toBe('');
      expect(t.definition.trim()).not.toBe('');
      expect(t.location.trim()).not.toBe('');
    }
  });

  it('points every location at a file that exists in the project', () => {
    for (const t of GLOSSARY) {
      const file = t.location.split(':')[0].split(';')[0].split(',')[0].trim();
      expect(file, t.term).toMatch(/^(app|tests)\//);
      expect(() => read(file), t.term).not.toThrow();
    }
  });
});

describe('check my understanding', () => {
  it('has at least 7 questions', () => {
    expect(QUIZ.length).toBeGreaterThanOrEqual(7);
  });

  it('gives each question four options and exactly one correct index inside them', () => {
    for (const q of QUIZ) {
      expect(q.options, q.id).toHaveLength(4);
      expect(q.answer, q.id).toBeGreaterThanOrEqual(0);
      expect(q.answer, q.id).toBeLessThanOrEqual(3);
      expect(new Set(q.options).size, q.id).toBe(4);
      expect(q.explanation.trim(), q.id).not.toBe('');
    }
  });
});

describe('code explainer excerpts', () => {
  it('copies every excerpt line verbatim from the named file', () => {
    const sections = [...LAYOUT, ...REQUEST_FLOW];
    for (const s of sections) {
      const source = read(s.file);
      for (const line of s.excerpt.split('\n')) {
        expect(source.includes(line.trim()), `${s.file}: ${line}`).toBe(true);
      }
    }
  });
});

describe('about this project', () => {
  it('quotes the README not-exercised list (markdown emphasis and line wraps aside)', () => {
    // Plain text: no bold or code markers, and every run of whitespace is one space.
    const plain = (text: string) => text.replace(/[*`]/g, '').replace(/\s+/g, ' ');
    const readme = plain(read('README.md'));
    for (const item of NOT_EXERCISED) {
      expect(readme.includes(plain(item)), item.slice(0, 60)).toBe(true);
    }
  });

  it('gives each acceptance criterion a status and evidence', () => {
    expect(ACCEPTANCE.length).toBeGreaterThanOrEqual(4);
    for (const c of ACCEPTANCE) {
      expect(['Met offline', 'Placeholder', 'Not run']).toContain(c.status);
      expect(c.evidence.trim()).not.toBe('');
    }
  });

  it('lists what is implemented', () => {
    expect(IMPLEMENTED.length).toBeGreaterThan(5);
  });
});

describe('tools and frameworks', () => {
  it('pins the Python versions named in pyproject.toml', () => {
    const pyproject = read('pyproject.toml');
    for (const pin of ['fastapi==0.169.0', 'uvicorn==0.38.0', 'pydantic==2.14.4', 'mcp==1.30.0', 'boto3==1.40.0', 'pypdf==7.4.2', 'python-docx==1.2.0']) {
      expect(pyproject.includes(pin), pin).toBe(true);
    }
  });

  it('lists no Azure, Redis, OpenTelemetry or LangChain entries as used', () => {
    const names = TOOL_GROUPS.flatMap((g) => g.tools.map((t) => t.name.toLowerCase()));
    for (const banned of ['azure', 'redis', 'opentelemetry', 'langchain', 'langgraph']) {
      expect(names.some((n) => n.includes(banned)), banned).toBe(false);
    }
    expect(NOT_USED.length).toBeGreaterThan(0);
  });
});
