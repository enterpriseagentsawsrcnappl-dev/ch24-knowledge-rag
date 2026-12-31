import { useState } from 'react';
import { QUIZ } from '../content/quiz';
import { Card, PageHeader, StatusCard } from '../components/ui';

const LETTERS = ['A', 'B', 'C', 'D'];

export function QuizPage() {
  const [picked, setPicked] = useState<Record<string, number>>({});
  const answered = Object.keys(picked).length;
  const correct = QUIZ.filter((q) => picked[q.id] === q.answer).length;

  return (
    <>
      <PageHeader
        eyebrow="Check My Understanding"
        title="Check My Understanding"
        subtitle="Each question has one correct answer. Answers come from the README and the code. Pick an option to see the explanation."
      />
      <div className="grid grid-3" style={{ marginBottom: 16 }}>
        <StatusCard label="Questions" value={QUIZ.length} hint="Four options each" tone="info" />
        <StatusCard label="Answered" value={`${answered} / ${QUIZ.length}`} tone="neutral" delay={60} />
        <StatusCard label="Correct" value={answered === 0 ? '-' : correct} hint={answered === QUIZ.length ? 'All answered' : 'Score so far'} tone="good" delay={120} />
      </div>
      {QUIZ.map((q, qi) => {
        const choice = picked[q.id];
        const done = choice !== undefined;
        return (
          <Card key={q.id} title={`${qi + 1}. ${q.question}`} delay={Math.min(qi, 6) * 40}>
            <fieldset style={{ border: 'none', padding: 0, margin: 0 }}>
              <legend className="sr-only">{q.question}</legend>
              <div className="stack">
                {q.options.map((opt, oi) => {
                  const cls = !done
                    ? 'option'
                    : oi === q.answer
                      ? 'option option-correct'
                      : oi === choice
                        ? 'option option-wrong'
                        : 'option';
                  return (
                    <button
                      key={opt}
                      type="button"
                      className={cls}
                      disabled={done}
                      aria-pressed={choice === oi}
                      onClick={() => setPicked((p) => ({ ...p, [q.id]: oi }))}
                    >
                      <span className="option-letter" aria-hidden="true">{LETTERS[oi]}</span>
                      <span>{opt}</span>
                    </button>
                  );
                })}
              </div>
            </fieldset>
            {done && (
              <div className="explain" role="note">
                <strong>{choice === q.answer ? 'Correct.' : `Not quite. The answer is ${LETTERS[q.answer]}.`}</strong> {q.explanation}
              </div>
            )}
          </Card>
        );
      })}
    </>
  );
}
