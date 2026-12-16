// 같은 진단 결과라도 작업 목적에 따라 먼저 할 일과 선택 사항이 달라진다.
// 목적은 화면에만 쓰며 데이터셋이나 학습 설정을 변경하지 않는다.
import type { CheckRead, TrainingStateRead } from '@/modules/retrieval/types'

export const GOALS = {
  training: '검색 모델 학습',
  index: '색인용 문서 준비',
  evaluation: '검색 성능 평가',
} as const
export type Goal = keyof typeof GOALS

export interface NextStep {
  action: 'add' | 'review' | 'helper' | 'split' | 'train' | 'evaluate' | 'beir' | 'corpus' | 'mine'
  title: string
  button: string
  issue?: CheckRead
}

interface GuideInput {
  goal: Goal
  documents: number
  queries: number
  leaks: number
  checks: CheckRead[]
  training: TrainingStateRead | null
  llm: boolean
  embedding: boolean
}

// 학습 서버의 최소 기준. 기존 분할을 바꾸기 전에 필요한 추가 데이터를 안내한다.
const MIN_TRAIN_QUERIES = 20

export function nextStep({ goal, documents, queries, leaks, checks, training, llm, embedding }: GuideInput): NextStep {
  if (!documents) return { action: 'add', title: '검색할 문서부터 가져오세요.', button: '문서 가져오기' }
  const open = checks.filter((check) => check.grade !== 'good' && (check.view_count || check.key === 'repeat'))
  const review = (issue: CheckRead, title: string): NextStep => ({ action: 'review', button: '검토하기', issue, title })
  const documentIssue = open.find((c) => c.stage === 1 && c.grade === 'bad') ?? open.find((c) => c.stage === 1)
  if (goal === 'index') {
    if (documentIssue)
      return review(documentIssue, '색인에 넣기 전에 문서 내용을 확인하세요. 지금 내보낼 수도 있습니다.')
    return {
      action: 'corpus',
      title: '정리한 문서와 원문, 처리 규칙을 ZIP 파일로 받을 수 있습니다.',
      button: '색인용 문서 내보내기',
    }
  }
  if (goal === 'training' && training?.run?.status === 'running') {
    return { action: 'train', title: '학습 중입니다. 진행률과 검증 점수를 확인하세요.', button: '학습 진행 보기' }
  }
  if (!queries) {
    if (documentIssue?.grade === 'bad') return review(documentIssue, '질문을 만들기 전에 문서의 문제를 확인하세요.')
    if (llm && goal === 'training') {
      return { action: 'helper', title: '문서를 바탕으로 질문과 정답을 만들 수 있습니다.', button: 'AI 도우미 열기' }
    }
    return {
      action: 'add',
      title: '실제 질문과 정답 문서를 연결한 데이터를 가져오세요.',
      button: '질문과 정답 가져오기',
    }
  }

  const conflict = open.find((check) => check.key === 'conflict')
  if (conflict) return review(conflict, '같은 문서에 정답과 오답이 모두 기록됐습니다. 맞는 판정을 확정하세요.')
  const missing = open.find((check) => check.key === 'no_positive')
  if (missing) return review(missing, '정답이 없는 질문에 정답 문서를 지정하거나 해당 질문을 제외하세요.')
  const serious = open.find((check) => check.grade === 'bad')
  if (serious) return review(serious, '검색 결과에 영향을 줄 수 있는 문제부터 확인하세요.')
  if (leaks)
    return {
      action: 'split',
      title: '같은 묶음이 여러 분할에 들어 있어 평가 점수가 부풀 수 있습니다.',
      button: '분할 중복 확인',
    }
  const plan = training?.plan
  if (goal === 'training' && documents < 2) {
    return { action: 'add', title: '정답과 비교할 수 있도록 문서가 최소 2개 필요합니다.', button: '문서 추가' }
  }
  if (goal === 'training' && queries < MIN_TRAIN_QUERIES + 1) {
    return { action: 'add', title: '학습 질문 20개와 별도의 평가 질문 1개 이상이 필요합니다.', button: '질문 추가' }
  }
  if (plan && !plan.eval_queries) {
    return {
      action: 'split',
      title: '평가에만 쓸 질문을 따로 두세요. 정답이 있는 질문이 필요합니다.',
      button: '평가 질문 나누기',
    }
  }
  if (goal === 'evaluation') {
    if (training?.models.some((model) => model.status === 'done')) {
      return { action: 'evaluate', title: '평가용 질문으로 검색 모델의 성능을 비교하세요.', button: '모델 평가 열기' }
    }
    return {
      action: 'beir',
      title: '문서와 질문, 정답을 BEIR 형식으로 받아 외부 모델을 평가할 수 있습니다.',
      button: '평가 파일 내보내기',
    }
  }
  if (plan && plan.train_queries < MIN_TRAIN_QUERIES) {
    return {
      action: 'split',
      title: '학습용으로 배정된 질문이 20개보다 적습니다. 분할과 제외된 질문을 확인하세요.',
      button: '학습 질문 확인',
    }
  }
  if (embedding && open.some((check) => check.key === 'no_negative')) {
    return {
      action: 'mine',
      title: '정답과 비슷한 오답을 추가하면 모델이 차이를 배우는 데 도움이 됩니다.',
      button: '오답 후보 확인',
    }
  }
  return {
    action: 'train',
    title: plan?.blocked || '학습에 쓸 데이터와 모델, 예상 시간을 확인하세요.',
    button: '학습 계획 열기',
  }
}

export function miningCounts(pool: number, target: number, trainingNegatives?: number) {
  return { pool: Math.max(pool, target), target, used: trainingNegatives }
}
