// 평가 검사의 낱말(이름 · 아이콘 · 정의 · 영향 · 조치), 질문 · 판정한 쪽 · 결정의 낱말, 서버의 검사 한 줄(CheckRead)을 표 한 줄(Check)로 바꾸기.
// 등급 · 수는 서버(overview.py)가 정한다. 화면은 낱말 · 등급 사다리 글 · 검토로 가는 주소만 붙인다.
// 진단 · 검토 · 데이터 탭의 문제 칩이 모두 이 낱말을 쓴다(검사 이름 = 문제 이름).
import {
  ArrowLeftRight,
  BadgeCheck,
  Bug,
  ChartBar,
  ChartPie,
  CircleDashed,
  Copy,
  FlaskConical,
  Ruler,
  Scale,
  Scaling,
  Tag,
  User,
  UserRoundX,
  Users,
  WandSparkles,
  Wrench,
  type LucideIcon,
} from '@lucide/vue'

import type { Check, CheckWords, LadderStep } from '@/system/diagnosis/grades'
import { fmt } from '@/system/format'

import type { CheckKey, CheckRead, Question, TaskAction, Who } from '@/modules/evaluation/types'

export const CHECK_WORDS: Record<CheckKey, CheckWords> = {
  // 1 시험지
  contaminated: {
    name: '학습 데이터와 겹친 과제',
    icon: FlaskConical,
    definition:
      '대조할 학습 데이터에 든 과제 · 8낱말 이어진 겹침이 과제 글의 50% 넘음 · 임베딩이 가까운 글을 LLM이 같은 문제(바꿔 씀 · 옮김)로 판정 · LLM 없으면 코사인 ≥ 0.9',
    impact: '점수 부풀림',
    fix: '평가에서 빼기',
  },
  duplicate: {
    name: '같은 과제',
    icon: Copy,
    definition: '글이 같거나 뜻이 거의 같은(임베딩 코사인 ≥ 0.95) 과제의 여분 · 번호가 가장 작은 과제는 남김',
    impact: '한 문제 여러 번',
    fix: '하나로 합치기',
  },
  tool_format: {
    name: '도구 호출 형식',
    icon: Wrench,
    definition: '인자 JSON 깨짐 · 정의에 없는 도구 · 인자 빠짐 · 모르는 인자 · 인자 형 · 호출과 결과의 짝 · 역할 순서',
    impact: '채점 전 실패',
    fix: '실패로 표시',
  },
  gold_suspect: {
    name: '사람 판정 의심',
    icon: UserRoundX,
    definition: '채점기와 사람 정답이 갈린 실행을 LLM이 선택지 순서를 바꿔 두 번 봤는데 두 번 모두 사람과 다름',
    impact: '틀린 정답',
    fix: '사람이 다시 판정',
  },
  unjudged: {
    name: '판정 전 실행',
    icon: CircleDashed,
    definition: '사람 정답이 없는 실행 · 판정이 없거나 가져온 평가자들의 판정이 갈림 · 모두 없으면 평가셋이 없음',
    impact: '평가셋에 안 듦',
    fix: '사람이 판정',
  },
  failure_skew: {
    name: '실패 유형 쏠림',
    icon: ChartPie,
    definition: '사람이 실패로 본 실행 가운데 가장 많은 실패 유형의 몫 · 실패 10건 넘을 때 잼',
    impact: '다른 실패 못 잼',
    fix: '다른 실패가 나오는 과제 더하기',
  },
  too_easy: {
    name: '너무 쉬운 과제',
    icon: BadgeCheck,
    definition: '사람 정답이 있는 실행이 모두 성공인 과제의 몫',
    impact: '모델 사이를 못 가름',
    fix: '어려운 과제 더하기',
  },
  // 2 채점 (지표)
  agreement: {
    name: '채점기 ↔ 사람 일치',
    icon: Scale,
    definition: '사람 정답이 있는 실행에서 채점기의 과제 성공 판정이 사람과 같은 몫 · 채점기는 분석의 판정 모델, 없으면 가져온 점수(≥ 0.5 성공)',
    impact: '틀린 점수',
    fix: '갈린 판정 다시 보기 · 채점기 다시 학습',
  },
  order_flip: {
    name: '순서 바꾸면 뒤집힘',
    icon: ArrowLeftRight,
    definition: '판정 모델에 선택지 순서만 바꿔 같은 질문을 두 번 물었을 때 답이 달라진 판정의 몫',
    impact: '점수 흔들림',
    fix: '채점기 다시 학습',
  },
  length_bias: {
    name: '긴 답 편향',
    icon: Scaling,
    definition: '답 길이 위 1/3에서 채점기의 성공률 − 사람의 성공률(%p) · 견줄 실행 20건 넘을 때 잼',
    impact: '말 많은 답 우대',
    fix: '긴 답의 실패 예 더하기',
  },
  rater_agreement: {
    name: '사람끼리 일치',
    icon: Users,
    definition: '평가자 둘 이상이 본 실행에서 판정이 모두 같은 몫 · 채점기가 넘기 어려운 상한 · 10건 넘을 때 잼',
    impact: '정답 흔들림',
    fix: '기준 고치기 · 갈린 판정 합의',
  },
  // 2 채점 (채점기 학습 데이터)
  unlabeled_hard: {
    name: '정답 없는 어려운 판정',
    icon: Tag,
    definition: '사람 정답이 없는데 판정 모델이 순서에 따라 뒤집히거나 확신이 넘길 범위 안인 실행 · 채점기가 배울 가장 값진 예',
    impact: '채점기 약한 곳',
    fix: 'LLM이 두 순서로 정답',
  },
  failure_examples: {
    name: '실패 예 부족',
    icon: Bug,
    definition: '채점기가 배울 실패 유형마다 예가 20건 넘게 있는지 · 사람이 본 실패 + 만든 실패',
    impact: '그 실패를 못 잡음',
    fix: '한 곳만 바꾼 실패 만들기',
  },
}

// 질문의 낱말 (단계 판정 · 실패 유형)
export const QUESTION_NAMES: Record<Question, string> = {
  outcome: '과제 성공',
  right_tool: '맞는 도구',
  args_grounded: '인자 근거',
  confirm: '확인 없이 실행',
  read_result: '결과 읽기',
  answer_grounded: '답 근거',
  format: '형식 오류',
  other: '그 밖',
}

// 사람이 고르는 실패 유형 (순서는 단계의 질문 순서)
export const FAILURE_KEYS: Question[] = [
  'right_tool',
  'args_grounded',
  'confirm',
  'read_result',
  'answer_grounded',
  'format',
  'other',
]

// 판정의 답 낱말
export const CHOICE_WORDS: Record<string, string> = {
  success: '성공',
  fail: '실패',
  yes: '예',
  no: '아니오',
  na: '해당 없음',
}

// 판정한 쪽의 낱말 (판정 기록의 judge)
export const JUDGE_WORDS: Record<string, string> = {
  human: '사람',
  rule: '규칙',
  import: '가져온 점수',
  decision_model: '판정 모델',
  llm: 'LLM',
}

// 과제 결정의 낱말
export const TASK_ACTION_WORDS: Record<TaskAction, { name: string; note: string; who: Who }> = {
  exclude: { name: '평가에서 빼기', note: '휴지통으로 · 되돌릴 수 있음', who: 'rule' },
  merge: { name: '하나로 합치기', note: '실행을 번호가 작은 과제로 · 여분은 뺌', who: 'rule' },
  keep: { name: '그대로 두기', note: '문제 아님 · 이 검사에서 다시 묻지 않음', who: 'human' },
}

// 결정 기록의 낱말 (한 뒤의 모양)
export const CHANGE_DONE_WORDS: Record<string, string> = {
  exclude: '뺌',
  merge: '합침',
  keep: '그대로 둠',
  verdict: '판정',
  fail: '실패 표시',
  synth: '실패 만듦',
}

// 출처의 낱말
export const SOURCE_WORDS: Record<string, string> = {
  original: '원본',
  synthetic: '만든 실패',
}

// 고치는 쪽의 낱말
export const WHO_WORDS: Record<Who, { name: string; icon: LucideIcon; tone: string }> = {
  rule: { name: '규칙', icon: Ruler, tone: 'bg-[color-mix(in_oklab,var(--success)_12%,var(--card))] text-success-ink' },
  decision_model: { name: '판정 모델', icon: Scale, tone: 'bg-accent text-accent-foreground' },
  llm: { name: 'LLM', icon: WandSparkles, tone: 'bg-[color-mix(in_oklab,var(--warning)_14%,var(--card))] text-warning-ink' },
  human: { name: '사람', icon: User, tone: 'bg-muted text-foreground' },
}

// 실행 하나의 문제가 아니라 데이터셋의 모양인 검사 (데이터 탭 거르기가 없다)
export const SHAPE_KEYS: CheckKey[] = ['failure_examples', 'too_easy']

// 사람 판정을 적는 검사 (검토의 결정이 성공 · 실패)
export const VERDICT_KEYS: CheckKey[] = [
  'unjudged',
  'gold_suspect',
  'agreement',
  'order_flip',
  'length_bias',
  'rater_agreement',
  'unlabeled_hard',
  'failure_skew',
  'tool_format',
]

const UNKNOWN_WORDS: CheckWords = { name: '검사', icon: ChartBar, definition: '', impact: '', fix: '' }

/** 검사 이름의 낱말. 모르는 검사면 이름만 key로. */
export function checkWords(key: string): CheckWords {
  return CHECK_WORDS[key as CheckKey] ?? { ...UNKNOWN_WORDS, name: key }
}

/** 퍼센트 글: 0.0123 → '1.2%' · 경계는 '1%'. */
export function percent(rate: number, digits = 1): string {
  return `${(rate * 100).toFixed(digits).replace(/\.0$/, '')}%`
}

/** 등급 사다리: 서버가 준 방식 · 경계를 글로. */
export function ladder(read: CheckRead): LadderStep[] {
  if (read.kind === 'any') return [{ grade: 'good', text: '0건' }, { grade: 'bad', text: '1건 이상' }]
  if (read.kind === 'warn_any') return [{ grade: 'good', text: '0건' }, { grade: 'warn', text: '1건 이상' }]
  if (read.kind === 'share') {
    return [
      { grade: 'good', text: `< ${percent(read.good_max, 0)}` },
      { grade: 'warn', text: `≥ ${percent(read.good_max, 0)}` },
    ]
  }
  if (read.kind === 'floor') {
    return [
      { grade: 'good', text: `≥ ${percent(read.good_max, 0)}` },
      { grade: 'warn', text: `≥ ${percent(read.warn_max, 0)}` },
      { grade: 'bad', text: `< ${percent(read.warn_max, 0)}` },
    ]
  }
  // 판정 전 실행: 경계가 100%면 '모두'가 심각이다.
  const badText = read.warn_max >= 1 ? '100%' : `≥ ${percent(read.warn_max, 0)}`
  return [
    { grade: 'good', text: `< ${percent(read.good_max, 0)}` },
    { grade: 'warn', text: read.warn_max >= 1 ? '< 100%' : `< ${percent(read.warn_max, 0)}` },
    { grade: 'bad', text: badText },
  ]
}

// 단위의 낱말 (분모 · 값 뒤)
const UNIT_WORDS = { task: '과제', run: '실행', type: '유형' } as const

/** 지표 · 몫 줄의 작은 글: 무엇을 몇 건 견줬는지. */
function metricSub(read: CheckRead): string {
  if (read.key === 'agreement') return `갈림 ${fmt(read.count)} / ${fmt(read.total)}건`
  if (read.key === 'order_flip') return `뒤집힘 ${fmt(read.count)} / 판정 ${fmt(read.total)}`
  if (read.key === 'rater_agreement') return `갈림 ${fmt(read.count)} / ${fmt(read.total)}건`
  if (read.key === 'length_bias') return `긴 답 ${fmt(read.total)}건 · %p`
  if (read.key === 'failure_skew') return `${read.detail} ${fmt(read.count)} / 실패 ${fmt(read.total)}`
  if (read.key === 'too_easy') return `모두 성공 ${fmt(read.count)} / 과제 ${fmt(read.total)}`
  return ''
}

/** 이 검사의 문제를 검토 큐로 볼 수 있는지 (실패 예 부족은 유형이라 볼 실행이 따로 없다). */
export function isReviewable(read: Pick<CheckRead, 'key' | 'unit'>): boolean {
  return read.unit !== 'type'
}

/** 서버의 검사 한 줄 → 검사 표 한 줄. [→]는 그 검사의 검토 큐로 간다. 그대로 둔 것이 있으면 작은 글에 수를 붙인다. */
export function toCheck(read: CheckRead, datasetId: number): Check {
  const words = checkWords(read.key)
  const kept = read.kept ? `그대로 둠 ${fmt(read.kept)}` : ''
  const isPercent = read.kind === 'floor' || read.kind === 'share'
  const unit = UNIT_WORDS[read.unit]
  const view =
    read.count > 0 && isReviewable(read)
      ? {
          to: { name: 'evaluation-review', params: { datasetId }, query: { check: read.key } },
          count: read.count,
          label: `검토 ${fmt(read.count)}${read.unit === 'task' ? '과제' : '건'}`,
        }
      : null
  if (isPercent) {
    return {
      key: read.key,
      grade: read.grade,
      value: (read.rate * 100).toFixed(0),
      unit: read.key === 'length_bias' ? '%p' : '%',
      sub: [metricSub(read), kept].filter(Boolean).join(' · '),
      ladder: ladder(read),
      definition: words.definition,
      scope: ['분모', read.key === 'length_bias' ? '답 길이 위 1/3' : `${unit} ${fmt(read.total)}`],
      view,
    }
  }
  if (read.unit === 'type') {
    return {
      key: read.key,
      grade: read.grade,
      value: fmt(read.count),
      unit: '유형',
      sub: read.detail,
      ladder: ladder(read),
      definition: words.definition,
      scope: ['분모', `실패 유형 ${fmt(read.total)}`],
      view: null,
    }
  }
  const rateText = read.kind === 'rate' ? `${percent(read.rate)} · ${unit} ${fmt(read.total)}` : ''
  return {
    key: read.key,
    grade: read.grade,
    value: fmt(read.count),
    unit: read.unit === 'task' ? '과제' : '건',
    sub: [rateText, kept].filter(Boolean).join(' · '),
    ladder: ladder(read),
    definition: words.definition,
    scope: ['분모', `평가에 쓰는 ${unit} ${fmt(read.total)}`],
    view,
  }
}

/** 단계 이름: 메시지 자리(0부터) → '단계 n'(1부터). */
export function stepLabel(step: number | null): string {
  return step === null ? '—' : `단계 ${step + 1}`
}
