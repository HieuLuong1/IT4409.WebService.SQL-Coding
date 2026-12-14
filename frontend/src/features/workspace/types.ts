import type { RoomDesign } from './design'

export interface PracticeDatabase {
  canEdit?: boolean
  createdBy?: string | null
  creatorName?: string | null
  creatorUsername?: string | null
  id: string
  databaseName: string
  note: string
  usedBy?: { id: string; name: string }[]
}
export interface DatabaseTable {
  schema: string
  name: string
  bytes: number
  dataBytes: number
  indexBytes: number
  estimatedRows: number | null
  columns: { name: string; type: string; nullable: boolean; default: string | null }[]
  constraints: { name: string; type: string; definition: string }[]
  indexes: { name: string; definition: string; bytes: number }[]
}
export interface DatabaseInspection {
  databaseName: string
  available: boolean
  databaseBytes: number | null
  tableCount: number
  dataBytes: number
  indexBytes: number
  tablesTruncated: boolean
  tables: DatabaseTable[]
}
export interface DatabasePage extends SqlResultData {
  offset: number
  limit: number
  hasNext: boolean
}
export type DatabaseTableName = Pick<DatabaseTable, 'schema' | 'name'>
export interface AttemptSampleData {
  tables: DatabaseTableName[]
  tablesTruncated: boolean
  table: DatabaseTableName | null
  structure: Pick<DatabaseTable, 'columns' | 'constraints'> | null
  page: DatabasePage | null
}
export interface Question {
  canEdit?: boolean
  revision?: string
  databaseId?: string | null
  databaseName?: string | null
  id: string
  content: string
  referenceSql: string
  expectedResult: unknown
  points: number
  order: number
  unlock: boolean
  isRequired?: boolean // Legacy snapshot metadata.
  prerequisiteIds?: string[]
  dependencyStatus?: 'needs_review' | 'reviewed' | 'stale' | 'legacy'
  dependenciesConfirmed?: boolean
  previewToken?: string
}
export interface BankQuestion extends Question {
  roomId: string | null
  roomName: string | null
}
export interface Submission {
  id: string
  attemptId: string
  userId: string
  studentName: string
  questionId: string
  query: string
  correct: boolean | null
  score: number | null
  createdAt: string
  /** Server-captured result for this exact submitted SQL; never supplied by the browser. */
  executionResult?: SqlResultData | null
  executionError?: string | null
}
export interface SubmissionReceipt {
  executionResult?: SqlResultData | null
  id: string
  score: number | null
  maxScore: number
  correct: boolean | null
  message: string
}
export interface RoomAttempt {
  questions?: Question[]
  definitionSaved?: boolean
  id: string
  roomId: string
  userId: string
  studentName: string
  databaseId: string | null
  startedAt: string
  submissionCount: number
  lastSubmittedAt: string | null
  status?: string
  endedAt?: string | null
  endsAt?: string | null
}
export interface SqlRowChanges {
  primaryKey: string[]
  count: number
  rows: {
    columns: string[]
    before: (string | null)[] | null
    after: (string | null)[] | null
    columnsTruncated: boolean
  }[]
}
export type SqlTableCheck = { schema: string; name: string } & (
  | {
      kind: 'rows'
      beforeRowCount: number
      afterRowCount: number
      rowChanges?: SqlRowChanges | null
    }
  | { kind: 'columns'; columns: string[] }
  | { kind: 'drop'; missing: boolean }
)

export interface DatabaseState {
  version: number
  digest: string
  tableChecks?: SqlTableCheck[]
  tables: {
    schema: string
    name: string
    kind: string
    rowCount: number
    columns: { name: string; type: string; nullable: boolean }[]
  }[]
}
export interface SqlResultData {
  rowDataId?: string
  totalRows?: number
  previewToken?: string
  rowCount?: number
  comparison?: 'table' | 'state' | 'table_and_state'
  tableDigest?: string
  templateDigest?: string
  databaseState?: DatabaseState
  databaseChanged?: boolean
  executionCode?: -1 | 0
  executionToken?: string
  executionError?: string | null
  columns: string[]
  rows: unknown[][]
  truncated: boolean
  message: string
}
export interface Room {
  currentAttempt?: Attempt | null
  submissionsDeferred?: boolean
  questionIds?: string[]
  questionRevisions?: Record<string, string>
  design?: RoomDesign | null
  id: string
  code: string
  name: string
  description: string
  visibility: 'public' | 'private'
  status: string
  canChangeDatabase?: boolean
  examDefinitionNeedsReview?: boolean
  examDefinitionFrozen?: boolean
  configuredStatus?: string
  duration: number | null
  startsAt: string | null
  endsAt: string | null
  createdAt: string
  memberCount: number
  joined?: boolean
  questionCount?: number
  submissionCount?: number
  attemptCount?: number
  databases: PracticeDatabase[]
  questions: Question[]
  submissions: Submission[]
  attempts?: RoomAttempt[]
}
export interface Student {
  id: number
  name: string
  username: string
}
export interface Attempt {
  questions?: Question[]
  definitionSaved?: boolean
  status?: 'active' | 'finished'
  state?: 'in_progress' | 'submitted' | 'expired'
  startedAt?: string
  endsAt?: string | null
  endedAt?: string | null
  resumed?: boolean
  databaseId?: string
  databaseName?: string | null
  id: string
  userId: string
  roomId: string
}


export interface RoomPage {
  items: Room[]
  total: number
  page: number
  pageSize: number
  counts: { all: number; exam: number; practice: number }
  stats: { total: number; open: number; databases: number; submissions: number }
}
