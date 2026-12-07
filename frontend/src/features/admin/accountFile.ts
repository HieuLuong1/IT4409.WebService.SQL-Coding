import type { BulkUserRow } from './api'
import { parseAccountList } from './accountList'

const MAX_FILE_BYTES = 10 * 1024 * 1024
const SUPPORTED_EXTENSIONS = new Set(['xlsx', 'csv', 'tsv', 'txt'])

type Matrix = string[][]

function extensionOf(name: string): string {
  return name.split('.').pop()?.toLowerCase() ?? ''
}

function detectDelimiter(line: string): string {
  const candidates = ['\t', ';', ',']
  let selected = '\t'
  let highest = 0
  for (const candidate of candidates) {
    let count = 0
    let quoted = false
    for (let index = 0; index < line.length; index++) {
      const char = line[index]
      if (char === '"') {
        if (quoted && line[index + 1] === '"') index++
        else quoted = !quoted
      } else if (!quoted && char === candidate) {
        count++
      }
    }
    if (count > highest) {
      highest = count
      selected = candidate
    }
  }
  return selected
}

function parseDelimited(content: string, delimiter: string): Matrix {
  const rows: Matrix = []
  let row: string[] = []
  let cell = ''
  let quoted = false
  for (let index = 0; index < content.length; index++) {
    const char = content[index]
    if (char === '"') {
      if (quoted && content[index + 1] === '"') {
        cell += '"'
        index++
      } else {
        quoted = !quoted
      }
    } else if (!quoted && char === delimiter) {
      row.push(cell.trim())
      cell = ''
    } else if (!quoted && (char === '\n' || char === '\r')) {
      if (char === '\r' && content[index + 1] === '\n') index++
      row.push(cell.trim())
      if (row.some((value) => value !== '')) rows.push(row)
      row = []
      cell = ''
    } else {
      cell += char
    }
  }
  row.push(cell.trim())
  if (row.some((value) => value !== '')) rows.push(row)
  return rows
}

function columnIndex(cellReference: string): number {
  const letters = cellReference.match(/[A-Z]+/i)?.[0]?.toUpperCase() ?? 'A'
  let result = 0
  for (const char of letters) result = result * 26 + char.charCodeAt(0) - 64
  return result - 1
}

async function inflateRaw(data: Uint8Array): Promise<Uint8Array> {
  if (typeof DecompressionStream === 'undefined') {
    throw new Error('Trình duyệt không hỗ trợ đọc Excel .xlsx. Hãy dùng Chrome/Edge phiên bản mới.')
  }
  const input = new Blob([data.slice().buffer as ArrayBuffer]).stream()
  const output = input.pipeThrough(new DecompressionStream('deflate-raw'))
  return new Uint8Array(await new Response(output).arrayBuffer())
}

async function readZipEntries(buffer: ArrayBuffer): Promise<Map<string, Uint8Array>> {
  const bytes = new Uint8Array(buffer)
  const view = new DataView(buffer)
  const signature = 0x06054b50
  let endRecord = -1
  const lowerBound = Math.max(0, bytes.length - 65_557)
  for (let offset = bytes.length - 22; offset >= lowerBound; offset--) {
    if (view.getUint32(offset, true) === signature) {
      endRecord = offset
      break
    }
  }
  if (endRecord < 0) throw new Error('File Excel không đúng định dạng .xlsx hoặc đã bị hỏng.')

  const entryCount = view.getUint16(endRecord + 10, true)
  let cursor = view.getUint32(endRecord + 16, true)
  const decoder = new TextDecoder()
  const entries = new Map<string, Uint8Array>()

  for (let index = 0; index < entryCount; index++) {
    if (view.getUint32(cursor, true) !== 0x02014b50) break
    const method = view.getUint16(cursor + 10, true)
    const compressedSize = view.getUint32(cursor + 20, true)
    const nameLength = view.getUint16(cursor + 28, true)
    const extraLength = view.getUint16(cursor + 30, true)
    const commentLength = view.getUint16(cursor + 32, true)
    const localOffset = view.getUint32(cursor + 42, true)
    const name = decoder.decode(bytes.slice(cursor + 46, cursor + 46 + nameLength))

    if (view.getUint32(localOffset, true) !== 0x04034b50) {
      throw new Error('Không đọc được cấu trúc file Excel.')
    }
    const localNameLength = view.getUint16(localOffset + 26, true)
    const localExtraLength = view.getUint16(localOffset + 28, true)
    const dataOffset = localOffset + 30 + localNameLength + localExtraLength
    const compressed = bytes.slice(dataOffset, dataOffset + compressedSize)

    if (method === 0) entries.set(name, compressed)
    else if (method === 8) entries.set(name, await inflateRaw(compressed))
    else throw new Error('File Excel sử dụng kiểu nén chưa được hỗ trợ.')

    cursor += 46 + nameLength + extraLength + commentLength
  }
  return entries
}

function xmlDocument(value: Uint8Array | undefined, filename: string): Document {
  if (!value) throw new Error(`File Excel thiếu thành phần ${filename}.`)
  const document = new DOMParser().parseFromString(
    new TextDecoder().decode(value),
    'application/xml',
  )
  if (document.getElementsByTagName('parsererror').length) {
    throw new Error(`Không đọc được dữ liệu XML trong ${filename}.`)
  }
  return document
}

async function parseXlsx(file: File): Promise<Matrix> {
  const entries = await readZipEntries(await file.arrayBuffer())
  const workbook = xmlDocument(entries.get('xl/workbook.xml'), 'xl/workbook.xml')
  const relationships = xmlDocument(
    entries.get('xl/_rels/workbook.xml.rels'),
    'workbook relationships',
  )
  const firstSheet = workbook.getElementsByTagNameNS('*', 'sheet')[0]
  if (!firstSheet) throw new Error('File Excel không có worksheet.')

  const relationshipId =
    firstSheet.getAttribute('r:id') ??
    firstSheet.getAttributeNS(
      'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
      'id',
    )
  const relationship = Array.from(relationships.getElementsByTagNameNS('*', 'Relationship')).find(
    (item) => item.getAttribute('Id') === relationshipId,
  )
  const target = relationship?.getAttribute('Target')
  if (!target) throw new Error('Không xác định được sheet đầu tiên trong file Excel.')
  const sheetPath = target.startsWith('/')
    ? target.slice(1)
    : target.startsWith('xl/')
      ? target
      : `xl/${target.replace(/^\.\//, '')}`
  const sheet = xmlDocument(entries.get(sheetPath), sheetPath)

  const sharedStringsEntry = entries.get('xl/sharedStrings.xml')
  const sharedStrings = sharedStringsEntry
    ? Array.from(
        xmlDocument(sharedStringsEntry, 'xl/sharedStrings.xml').getElementsByTagNameNS('*', 'si'),
      ).map((item) =>
        Array.from(item.getElementsByTagNameNS('*', 't'))
          .map((node) => node.textContent ?? '')
          .join(''),
      )
    : []

  const result: Matrix = []
  for (const xmlRow of Array.from(sheet.getElementsByTagNameNS('*', 'row'))) {
    const cells: string[] = []
    for (const xmlCell of Array.from(xmlRow.getElementsByTagNameNS('*', 'c'))) {
      const index = columnIndex(xmlCell.getAttribute('r') ?? 'A1')
      const type = xmlCell.getAttribute('t')
      const value =
        type === 'inlineStr'
          ? Array.from(xmlCell.getElementsByTagNameNS('*', 't'))
              .map((node) => node.textContent ?? '')
              .join('')
          : (() => {
              const raw = xmlCell.getElementsByTagNameNS('*', 'v')[0]?.textContent ?? ''
              return type === 's' ? (sharedStrings[Number(raw)] ?? '') : raw
            })()
      cells[index] = value.trim()
    }
    if (cells.some((value) => Boolean(value?.trim())))
      result.push(cells.map((value) => value ?? ''))
  }
  return result
}

function matrixToRows(matrix: Matrix): BulkUserRow[] {
  const normalized = matrix.map((row) => row.slice(0, 4).map((value) => value ?? ''))
  return parseAccountList(normalized.map((row) => row.join('\t')).join('\n'))
}

export async function readAccountFile(
  file: File,
): Promise<{ rows: BulkUserRow[]; fileName: string }> {
  if (file.size > MAX_FILE_BYTES)
    throw new Error('File vượt quá 10 MB. Hãy chia danh sách thành file nhỏ hơn.')
  const extension = extensionOf(file.name)
  if (!SUPPORTED_EXTENSIONS.has(extension)) {
    throw new Error('Chỉ hỗ trợ file .xlsx, .csv, .tsv hoặc .txt.')
  }

  let matrix: Matrix
  if (extension === 'xlsx') {
    matrix = await parseXlsx(file)
  } else {
    const content = await file.text()
    const firstLine = content.split(/\r?\n/, 1)[0] ?? ''
    const delimiter = extension === 'tsv' ? '\t' : detectDelimiter(firstLine)
    matrix = parseDelimited(content.replace(/^\uFEFF/, ''), delimiter)
  }

  const rows = matrixToRows(matrix)
  if (rows.length === 0) throw new Error('File không có dòng tài khoản hợp lệ.')
  return { rows, fileName: file.name }
}
