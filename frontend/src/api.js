/**
 * 后端约定：前端统一走 /api/*，由 Vite 代理到 8007。
 * 当前约定接口：POST /api/meet/recommend
 * - 请求：multipart/form-data，字段名 audio
 * - 响应 JSON：{ text/answer, asr_text, audio_base64, audio_mime, ... }
 */
export async function requestMeetRecommend(audioBlob) {
  const formData = new FormData()
  const extension = guessExtension(audioBlob.type)
  formData.append('audio', audioBlob, `recording.${extension}`)

  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), 180_000)

  let response
  try {
    response = await fetch('/api/meet/recommend', {
      method: 'POST',
      body: formData,
      signal: controller.signal,
    })
  } catch (error) {
    if (error?.name === 'AbortError') {
      throw new Error('请求超时：后端超过 180 秒没有返回，请检查后端终端日志。')
    }
    throw new Error(error?.message || '网络请求失败，请确认前端与后端都在运行。')
  } finally {
    clearTimeout(timeoutId)
  }

  if (!response.ok) {
    let detail = `请求失败（${response.status}）`
    try {
      const data = await response.json()
      if (data?.detail || data?.message) {
        detail = data.detail || data.message
      }
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail)
  }

  const contentType = response.headers.get('content-type') || ''

  if (contentType.includes('application/json')) {
    const data = await response.json()
    let audioBlobResult = null
    if (data.audio_base64) {
      audioBlobResult = base64ToBlob(data.audio_base64, data.audio_mime || 'audio/wav')
    }

    return {
      text: data.answer || data.text || '',
      asrText: data.asr_text || '',
      filename: data.filename || '',
      requestId: data.request_id || '',
      audioUrl: data.audioUrl || data.audio_url || null,
      audioBlob: audioBlobResult,
    }
  }

  const audioBlobResult = await response.blob()
  return {
    text: response.headers.get('x-answer-text') || '',
    asrText: '',
    filename: '',
    requestId: '',
    audioUrl: null,
    audioBlob: audioBlobResult,
  }
}

function base64ToBlob(base64, mimeType) {
  const binary = atob(base64)
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i)
  }
  return new Blob([bytes], { type: mimeType })
}

function guessExtension(mimeType) {
  if (!mimeType) return 'webm'
  if (mimeType.includes('ogg')) return 'ogg'
  if (mimeType.includes('mp4')) return 'mp4'
  if (mimeType.includes('mpeg') || mimeType.includes('mp3')) return 'mp3'
  if (mimeType.includes('wav')) return 'wav'
  return 'webm'
}
