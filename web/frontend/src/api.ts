import type {
  AgentRun,
  ApiResult,
  Id,
  Incident,
  IncidentSummary,
  ReviewRequest,
  ReviewState,
  UploadVideoRequest,
  Video,
  VideoAnalysis,
  VideoPage,
  VideoQuery,
} from './types'

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
    this.name = 'ApiError'
  }
}

function isAbortError(error: unknown): boolean {
  return typeof error === 'object' && error !== null && 'name' in error && error.name === 'AbortError'
}

function isApiResult(value: unknown): value is ApiResult<unknown> {
  return typeof value === 'object' && value !== null
    && 'success' in value && typeof value.success === 'boolean'
    && 'message' in value && typeof value.message === 'string'
    && 'data' in value
}

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  headers.set('Accept', 'application/json')
  let response: Response
  try {
    response = await fetch(url, { ...options, headers })
  } catch (error) {
    if (isAbortError(error)) throw error
    throw new ApiError('网络请求失败，请检查连接后重试', 0)
  }

  let payload: unknown
  try {
    payload = await response.json()
  } catch (error) {
    if (isAbortError(error)) throw error
    throw new ApiError(response.ok ? '服务器响应格式无效' : `请求失败（${response.status}）`, response.status)
  }

  if (!response.ok) {
    throw new ApiError(isApiResult(payload) && payload.message
      ? payload.message : `请求失败（${response.status}）`, response.status)
  }
  if (!isApiResult(payload)) throw new ApiError('服务器响应格式无效', response.status)
  if (!payload.success) throw new ApiError(payload.message || '请求失败', response.status)
  return payload.data as T
}

const incidentPath = (caseId: Id) => `/api/fire-incidents/${encodeURIComponent(caseId)}`
const analysisPath = (videoId: Id) => `/api/videos/${encodeURIComponent(videoId)}/analysis`
const runsPath = (caseId: Id) => `${incidentPath(caseId)}/agent-runs`

export const api = {
  listVideos(query: VideoQuery, signal?: AbortSignal): Promise<VideoPage> {
    const params = new URLSearchParams({ page: String(query.page), pageSize: String(query.pageSize) })
    if (query.keyword !== undefined) params.set('keyword', query.keyword)
    return request(`/api/videos/page?${params}`, { signal })
  },

  uploadVideo(upload: UploadVideoRequest, signal?: AbortSignal): Promise<Video> {
    const body = new FormData()
    body.append('title', upload.title)
    body.append('description', upload.description)
    body.append('file', upload.file)
    // The browser supplies the multipart boundary; do not set Content-Type here.
    return request('/api/videos', { method: 'POST', body, signal })
  },

  getAnalysis(videoId: Id, signal?: AbortSignal): Promise<VideoAnalysis> {
    return request(analysisPath(videoId), { signal })
  },

  startAnalysis(videoId: Id, signal?: AbortSignal): Promise<VideoAnalysis> {
    return request(analysisPath(videoId), { method: 'POST', signal })
  },

  retryAnalysis(videoId: Id, signal?: AbortSignal): Promise<VideoAnalysis> {
    return request(`${analysisPath(videoId)}/retry`, { method: 'POST', signal })
  },

  listIncidents(signal?: AbortSignal): Promise<IncidentSummary[]> {
    return request('/api/fire-incidents', { signal })
  },

  getIncident(caseId: Id, signal?: AbortSignal): Promise<Incident> {
    return request(incidentPath(caseId), { signal })
  },

  listReviews(caseId: Id, signal?: AbortSignal): Promise<ReviewState> {
    return request(`${incidentPath(caseId)}/reviews`, { signal })
  },

  submitReview(caseId: Id, review: ReviewRequest, signal?: AbortSignal): Promise<ReviewState> {
    return request(`${incidentPath(caseId)}/reviews`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Review-Intent': 'human-review' },
      body: JSON.stringify(review),
      signal,
    })
  },

  listAgentRuns(caseId: Id, signal?: AbortSignal): Promise<AgentRun[]> {
    return request(runsPath(caseId), { signal })
  },

  startAgentRun(caseId: Id, signal?: AbortSignal): Promise<AgentRun> {
    return request(runsPath(caseId), { method: 'POST', signal })
  },

  getAgentRun(caseId: Id, runId: Id, signal?: AbortSignal): Promise<AgentRun> {
    return request(`${runsPath(caseId)}/${encodeURIComponent(runId)}`, { signal })
  },

  subscribeAgentRun(
    caseId: Id,
    runId: Id,
    onRun: (run: AgentRun) => void,
    onError: (error: Error) => void,
  ): () => void {
    const stream = new EventSource(`${runsPath(caseId)}/${encodeURIComponent(runId)}/stream`)
    let closed = false
    const close = () => {
      if (closed) return
      closed = true
      stream.close()
    }
    stream.addEventListener('run', (event) => {
      if (closed) return
      let run: AgentRun
      try {
        run = JSON.parse((event as MessageEvent<string>).data) as AgentRun
        if (!run || run.id !== runId || run.caseId !== caseId || typeof run.status !== 'string') {
          throw new Error('运行事件与当前事件不匹配')
        }
      } catch {
        close()
        onError(new ApiError('分析状态事件格式无效或身份不匹配', 0))
        return
      }
      if (run.status !== 'PENDING') close()
      onRun(run)
    })
    stream.onerror = () => {
      if (closed) return
      close()
      onError(new ApiError('分析状态连接已断开，请重新查询运行状态', 0))
    }
    return close
  },
}
