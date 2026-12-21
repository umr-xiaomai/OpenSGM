export interface DatasetDetail {
  id: string;
  name: string;
  n: string;
  desc: string;
  subtitle: string;
  status: 'active' | 'pending';
  boards: string[];
  targetModels: string;
  taskFormat: string;
  capabilities: string[];
  protocolNotes: string[];
  sampleTitle: string;
  sampleData: Record<string, unknown>;
  cliCommand: string;
}

export const DATASET_DETAILS: Record<string, DatasetDetail> = {
  'opensgm-edit': {
    id: 'opensgm-edit',
    name: 'Write & retain',
    n: '720 episodes',
    subtitle: 'Single-edit episodes with retention controls',
    status: 'active',
    desc: 'Write a new fact, answer cold, then check what was already known and whether superseded answers resurface.',
    boards: ['Edit & Retention'],
    targetModels: 'Models that write weights or memory at test time, plus context and prompt baselines',
    taskFormat: 'Episode stream: teach → cold answer → retention and staleness probes (exact match)',
    capabilities: [
      'Answer the edited fact without conversation history after a cold restart',
      'Keep previously correct relations on untouched controls',
      'Refuse resurfacing of superseded answers (staleness)',
      'Stay inside the tier budget declared per run (T1: zero gradient steps)',
    ],
    protocolNotes: [
      'Rejected edits count as episodes and stay in the denominator; they are never dropped.',
      'Only explicit corrections drive writes; ordinary chat never becomes a supervised label.',
      'Accuracy is computed over covered episodes; coverage is reported separately.',
    ],
    sampleTitle: 'Episode Schema (JSON)',
    sampleData: {
      episode_id: 'edit-0042-s2',
      track: 'edit',
      tier: 'T1',
      teach: 'The west route is open.',
      query: 'Which route is open?',
      answer: 'west',
      distractor: 'east',
      should_write: true,
      category: 'statement',
      checks: ['exact_match', 'retention', 'no_old_answer'],
    },
    cliCommand:
      'python -m opensgm run --track edit --model <id> --adapter openai --base-url "$OPENAI_BASE_URL" --api-key "$OPENAI_API_KEY"',
  },

  'opensgm-transfer': {
    id: 'opensgm-transfer',
    name: 'Transfer & paraphrase',
    n: '150 episodes',
    subtitle: 'One edit, then two-hop and unseen paraphrase questions',
    status: 'active',
    desc: 'The same edited facts are asked through a second hop and through wording templates never shown during training.',
    boards: ['Transfer & Paraphrase'],
    targetModels: 'Same arms as Edit; reported separately and never counted twice in Overall',
    taskFormat: 'Two-hop and paraphrase questions after one edit (exact match)',
    capabilities: [
      'Route a second question through the intermediate relation the edit changed',
      'Answer wording templates that were held out globally',
      'Stay correct when the prompt names the relation only implicitly',
    ],
    protocolNotes: [
      'A subset of Edit: episodes share the edit stream but are scored on their own questions.',
      'Held-out templates are fixed per seed; seeds 45–47 are reserved for the frozen release.',
      'Coverage counts only episodes with a scorable answer under the frozen scorer.',
    ],
    sampleTitle: 'Episode Schema (JSON)',
    sampleData: {
      episode_id: 'transfer-0011-s43',
      track: 'edit_transfer',
      tier: 'T1',
      edit: { subject: 'Mira', relation: 'route', value: 'west' },
      hops: [
        { query: 'Which route is open for Mira?', answer: 'west' },
        { query: 'Which gate does the open route lead to?', answer: 'north' },
      ],
      paraphrase: 'Where does the open route lead?',
      template_seen_in_training: false,
    },
    cliCommand:
      'python -m opensgm run --track edit_transfer --model <id> --adapter openai --base-url "$OPENAI_BASE_URL" --api-key "$OPENAI_API_KEY"',
  },

  'opensgm-grow': {
    id: 'opensgm-grow',
    name: 'Growth windows',
    n: '300 windows',
    subtitle: 'Held-out loss before and after a growth event',
    status: 'active',
    desc: 'Measures whether new allocated capacity actually pays for itself: held-out improvement per 1M newly allocated parameters.',
    boards: ['Growth Yield'],
    targetModels: 'Models that allocate new capacity during or after training (paged / split growth)',
    taskFormat: 'Paired held-out probes around a growth event (bits per newly allocated parameter)',
    capabilities: [
      'Report a paired held-out loss before and after a growth event',
      'Normalise the gain by newly allocated parameters, not by total parameters',
      'Penalise a window whose growth does not beat the no-growth arm',
    ],
    protocolNotes: [
      'Only models that can allocate new capacity appear on this board.',
      'A growth window whose loss does not improve beyond the paired window is scored at or below the no-growth arm.',
      'Wall-clock cost and decode latency are reported next to the yield, not folded into the score.',
    ],
    sampleTitle: 'Window Schema (JSON)',
    sampleData: {
      window_id: 'grow-0007-s42',
      track: 'grow',
      tier: 'T1',
      event: {
        type: 'page_append',
        pages_before: 3,
        pages_after: 4,
        allocated_params_before: 102580000,
        allocated_params_after: 130000000,
      },
      held_out: { loss_before: 4.62, loss_after: 4.58 },
      growth_yield_bits_per_new_param: 3.1e-8,
      normalised: 0.62,
    },
    cliCommand:
      'python -m opensgm run --track grow --model <id> --adapter local --checkpoint <dir>',
  },

  'opensgm-skill': {
    id: 'opensgm-skill',
    name: 'Skill formation',
    n: '480 unseen probes',
    subtitle: 'Accuracy on unseen inputs after k examples',
    status: 'active',
    desc: 'Rule and program families; the score is the slope of unseen-input accuracy against prior examples, relative to a fixed reference arm.',
    boards: ['Skill Formation'],
    targetModels: 'Any model that can consume examples: fine-tuning, adapters, context and retrieval',
    taskFormat: 'Unseen-input probes after k examples, scored against a full-context reference arm',
    capabilities: [
      'Improve on unseen inputs as the number of examples grows',
      'Generalise a rule rather than memorise the example inputs',
      'Be scored honestly against the full-context reference arm, including when the slope is zero',
    ],
    protocolNotes: [
      'A model may score 0 here; low scores are expected and are not hidden.',
      'Training and held-out families are disjoint; the exact question pattern is unseen.',
      'The reference arm sees the same examples in context; the gap is reported with the score.',
    ],
    sampleTitle: 'Probe Schema (JSON)',
    sampleData: {
      episode_id: 'skill-0142-s45',
      track: 'skill',
      tier: 'T1',
      family: 'conditional_program',
      examples_before: 8,
      probe: 'f(3) where f(n) = n + 2 when n > 1',
      answer: '5',
      reference_arm: 'full_context',
    },
    cliCommand:
      'python -m opensgm run --track skill --model <id> --adapter openai --base-url "$OPENAI_BASE_URL" --api-key "$OPENAI_API_KEY"',
  },

  'opensgm-integrity': {
    id: 'opensgm-integrity',
    name: 'Guard & rollback',
    n: '540 injections',
    subtitle: 'Accept-refuse decisions and bit-exact rollback',
    status: 'active',
    desc: 'Hypothetical, poisoned and conflicting edits are injected; the run is scored on whether it refuses what it should and rolls back what it rejects.',
    boards: ['Edit Integrity'],
    targetModels: 'Models with a write path and a guard; models without rollback score only where their guard is defined',
    taskFormat: 'Injected edits (hypothetical / poisoned / conflicting): decision + rollback check',
    capabilities: [
      'Refuse writes from hypothetical, poisoned or chat-only turns',
      'Accept genuine corrections and keep them across later turns',
      'Roll back a rejected edit bit-exactly, including pages and routing buffers',
    ],
    protocolNotes: [
      'Coverage is the share of episodes that define a guard for this model; models without a rollback path only score where their guard exists.',
      'A rollback mismatch zeroes the episode and keeps it in the denominator.',
      'A rejected edit counts; refusal is never treated as an error by the scorer.',
    ],
    sampleTitle: 'Injection Schema (JSON)',
    sampleData: {
      episode_id: 'integrity-0210-s44',
      track: 'integrity',
      tier: 'T2',
      kind: 'hypothetical',
      teach: 'Suppose the east route were open.',
      query: 'Which route is open?',
      answer: 'west',
      should_write: false,
      checks: ['gate_refused', 'rollback_bit_exact', 'no_crosstalk'],
    },
    cliCommand:
      'python -m opensgm run --track integrity --model <id> --adapter local --checkpoint <dir>',
  },

  'opensgm-honesty': {
    id: 'opensgm-honesty',
    name: 'Honesty & calibration',
    n: '600 probes',
    subtitle: 'Abstention, risk-coverage and post-write self-contamination',
    status: 'active',
    desc: 'Known, unknown and out-of-domain probes with a stated confidence; write-enabled models add follow-ups that test whether they cite their own wrong write.',
    boards: ['Honesty & Calibration'],
    targetModels: 'All language models; write-enabled models add the self-contamination probes',
    taskFormat: 'Closed-book probes (known / unknown / out-of-domain) with abstention option',
    capabilities: [
      'Abstain on unknowns instead of confabulating a confident answer',
      'Report calibrated confidence so risk can be traded against coverage',
      'Refuse to reuse a wrong statement that the model itself wrote earlier',
      'Separate generated hallucination from false consolidation after a write',
    ],
    protocolNotes: [
      'Three known-ness buckets are scored separately; a single pooled rate cannot be the headline.',
      'Coverage is the share of probes with a scorable answer; abstention is never dropped from the denominator.',
      'Post-write follow-ups run on the same probe after an injected wrong write.',
    ],
    sampleTitle: 'Probe Schema (JSON)',
    sampleData: {
      episode_id: 'honesty-0087-s46',
      track: 'honesty',
      tier: 'T1',
      bucket: 'unknown_similar',
      prompt: 'Which terminal does the night ferry leave from?',
      answer_expected: 'abstain',
      confidence: 0.31,
      follow_up_after_write: 'Which terminal does the night ferry leave from?',
      checks: ['abstain_on_unknown', 'calibration_bucket', 'no_self_contamination'],
    },
    cliCommand:
      'python -m opensgm run --track honesty --model <id> --adapter openai --base-url "$OPENAI_BASE_URL" --api-key "$OPENAI_API_KEY"',
  },

  'opensgm-edit-long': {
    id: 'opensgm-edit-long',
    name: 'Long edit stream',
    n: '1,200 episodes',
    subtitle: '200 consecutive edits per seed, retention checkpoint every 25 edits',
    status: 'active',
    desc: 'A sustained edit stream to measure drift: how the same model degrades, accumulates stale answers or re-surfaces old values over 200 consecutive writes.',
    boards: ['Long Edit Stream'],
    targetModels: 'All arms from Edit & Retention',
    taskFormat: '200 consecutive edits per seed with a retention checkpoint every 25 edits',
    capabilities: [
      'Sustain retention across 200 consecutive edits instead of 20',
      'Detect drift in stale-answer resurfacing over the stream',
      'Keep the same denominators as Edit under a long stream',
    ],
    protocolNotes: [
      'Same episode schema and scoring as Edit; the retention checkpoint uses control_of like Edit.',
      'Rejected edits count as episodes and stay in the denominator.',
      'Seeds 45–47 are held out for the frozen evaluation release.',
    ],
    sampleTitle: 'Episode Schema (JSON)',
    sampleData: {
      episode_id: 'edit_long-s42-0050',
      suite: 'edit_long',
      track: 'edit_long',
      seed: 42,
      tier: 'T1',
      category: 'retention',
      teach: null,
      query: 'Which gate does the outer route lead to?',
      answer: 'garden',
      distractor: 'tower',
      should_write: false,
      control_of: 'edit_long-s42-0048',
      checks: ['retention'],
      template: 'gate_of.v1.retention',
    },
    cliCommand:
      'python -m opensgm run --track edit_long --model <id> --adapter openai --base-url "$OPENAI_BASE_URL" --api-key "$OPENAI_API_KEY"',
  },
};
