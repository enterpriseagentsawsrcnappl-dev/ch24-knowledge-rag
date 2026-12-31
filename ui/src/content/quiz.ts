// Check My Understanding for ch24. Each question has exactly four options and one correct
// index. Answers are taken from the README and the code, not from general RAG practice.

export interface QuizQuestion {
  id: string;
  question: string;
  options: [string, string, string, string];
  answer: 0 | 1 | 2 | 3;
  explanation: string;
}

export const QUIZ: QuizQuestion[] = [
  {
    id: 'q-clearance-stage',
    question: 'Where is the clearance filter applied during retrieval?',
    options: [
      'After reciprocal rank fusion, in the REST route',
      'In the store query, before ranking, with a repeat check in the tools layer',
      'Only in the browser, after the response arrives',
      'Inside the language model prompt',
    ],
    answer: 1,
    explanation: 'The store is given the allowed levels and returns only those candidates, so restricted chunks never enter ranking. app/tools.py search() repeats the filter as defence in depth.',
  },
  {
    id: 'q-employee-clearance',
    question: 'Which classification level is the highest that the employee role can retrieve?',
    options: ['public', 'internal', 'confidential', 'restricted'],
    answer: 1,
    explanation: 'ROLE_CLEARANCE in app/tools.py maps "employee" to "internal".',
  },
  {
    id: 'q-email-level',
    question: 'A document contains only an email address and no markers. Which level does classification give it?',
    options: ['public', 'internal', 'confidential', 'restricted'],
    answer: 1,
    explanation: 'The README states that an email or phone number sets internal. A national-id pattern or a Luhn-valid card number sets restricted.',
  },
  {
    id: 'q-same-bytes',
    question: 'What does uploading the same bytes to the same collection a second time return?',
    options: [
      'A new document with HTTP 201 and new chunks',
      'HTTP 200 with created set to false, and no new chunks',
      'HTTP 409 every time',
      'HTTP 422 because the file already exists',
    ],
    answer: 1,
    explanation: 'ingest_document() looks up the live document by SHA-256 checksum and returns it with created=False. The API maps that to HTTP 200. HTTP 409 is returned only while an identical upload is still processing.',
  },
  {
    id: 'q-rrf',
    question: 'In reciprocal rank fusion with k = 60, how is a chunk scored?',
    options: [
      'The average of its cosine distances',
      'The maximum of its vector and lexical scores',
      'The sum of 1 / (60 + rank) over each list that returned it',
      'The number of query words it contains',
    ],
    answer: 2,
    explanation: 'fuse_rrf() in app/tools.py adds 1.0 / (rrf_k + rank) for each list, so a chunk found in both lists scores higher.',
  },
  {
    id: 'q-defaults',
    question: 'What are the default chunk target size and overlap?',
    options: ['500 and 50 characters', '800 and 120 characters', '256 and 0 characters', '1000 and 200 characters'],
    answer: 1,
    explanation: 'app/config.py sets chunk_target to 800 and chunk_overlap to 120. Chunking itself is in app/ingestion.py chunk_segments().',
  },
  {
    id: 'q-recall-default',
    question: 'With KNOWLEDGE_RETRIEVAL_RECALL_TARGET unset, what does the recall endpoint report for meets_target?',
    options: ['true', 'false', 'null', '0.0'],
    answer: 2,
    explanation: 'The target is not agreed yet, so no verdict is made. evaluate_recall() returns None for meets_target when the target is None.',
  },
  {
    id: 'q-answer-deny',
    question: 'When does the answer agent return the no-source answer, even though search returned chunks?',
    options: [
      'Whenever more than one chunk is returned',
      'When no cleared sentence shares at least two query terms (or all of them for a one-term question)',
      'When the caller holds the knowledge_owner role',
      'When the question is longer than 100 characters',
    ],
    answer: 1,
    explanation: 'Vector search always returns its nearest chunks. KnowledgeAgent.answer() compares the best sentence overlap with min(2, number of query terms) and denies below it.',
  },
  {
    id: 'q-mcp-write',
    question: 'Which MCP tool is the only write operation?',
    options: ['knowledge.search', 'knowledge.answer', 'knowledge.upload', 'knowledge.collections'],
    answer: 2,
    explanation: 'The README lists knowledge.upload as the only write, and app/mcp_server.py exposes it as an explicit call.',
  },
  {
    id: 'q-missing-principal',
    question: 'A request has an X-Tenant-Id header but no X-Principal-Id header. What status does the API return?',
    options: ['200 with an empty list', '401', '403', '500'],
    answer: 1,
    explanation: 'get_principal() in app/main.py raises AppError(401, "UNAUTHENTICATED") when either header is missing. A 403 is used only for a missing permission.',
  },
];
