import type {
  DatasetType,
  ImportRun,
  ImportIssue,
} from '../types/imports'

const MAX_UPLOAD_BYTES = 5 * 1024 * 1024

async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(
    `/api/imports${path}`,
    {
      ...options,
      credentials: 'same-origin',
      cache: 'no-store',
      headers: {
        Accept: 'application/json',
        ...options.headers,
      },
    },
  )

  if (!response.ok) {
    const messages: Record<number, string> = {
      400: 'Please select a valid CSV file.',
      401: 'Your session has expired. Please sign in again.',
      403: 'This request is not permitted.',
      404: 'The requested import was not found.',
      413: 'The file exceeds the 5 MiB size limit.',
      415: 'Only CSV files are supported.',
      422: 'The import request is invalid.',
    }

    throw new Error(
      messages[response.status]
      ?? 'The server could not complete the request.',
    )
  }

  return await response.json() as T
}

export async function uploadDataset(
  dataset: DatasetType,
  file: File,
): Promise<ImportRun> {
  if (!file.name.toLowerCase().endsWith('.csv')) {
    throw new Error('Please select a CSV file.')
  }

  if (file.size === 0) {
    throw new Error('The selected file is empty.')
  }

  if (file.size > MAX_UPLOAD_BYTES) {
    throw new Error(
      'The file exceeds the 5 MiB size limit.',
    )
  }

  // HTTP headers cannot safely contain arbitrary
  // Unicode characters. Use a safe transport name.
  const filename = file.name.replace(
    /[^\x20-\x7E]/g,
    '_',
  )

  return request<ImportRun>(
    `/${dataset}`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'text/csv',
        'X-Filename': filename,
      },
      body: file,
    },
  )
}

export function getImportHistory(
  limit = 25,
  offset = 0,
  signal?: AbortSignal,
): Promise<ImportRun[]> {
  return request<ImportRun[]>(
    `?limit=${limit}&offset=${offset}`,
    { signal },
  )
}

export function getImportIssues(
  runId: number,
  limit = 50,
  offset = 0,
): Promise<ImportIssue[]> {
  return request<ImportIssue[]>(
    `/${runId}/issues?limit=${limit}&offset=${offset}`,
  )
}
