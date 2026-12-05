import { useEffect, useRef, useState } from 'react'
import { requestMeetRecommend } from './api'
import './App.css'

const STATUS = {
  idle: 'idle',
  recording: 'recording',
  uploading: 'uploading',
  playing: 'playing',
  done: 'done',
  error: 'error',
}

const STEPS = ['录音', '转文字', '提位置', '荐地点', '语音答']

export default function App() {
  const [status, setStatus] = useState(STATUS.idle)
  const [errorMessage, setErrorMessage] = useState('')
  const [answerText, setAnswerText] = useState('')
  const [asrText, setAsrText] = useState('')
  const [savedFilename, setSavedFilename] = useState('')
  const [seconds, setSeconds] = useState(0)

  const mediaRecorderRef = useRef(null)
  const chunksRef = useRef([])
  const streamRef = useRef(null)
  const timerRef = useRef(null)
  const shouldSubmitRef = useRef(false)
  const playbackUrlRef = useRef(null)
  const playbackAudioRef = useRef(null)

  useEffect(() => {
    return () => {
      clearInterval(timerRef.current)
      stopStream()
      stopPlayback()
      if (playbackUrlRef.current) {
        URL.revokeObjectURL(playbackUrlRef.current)
      }
    }
  }, [])

  function clearTimer() {
    clearInterval(timerRef.current)
    timerRef.current = null
  }

  function stopStream() {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop())
      streamRef.current = null
    }
  }

  function stopPlayback() {
    if (playbackAudioRef.current) {
      playbackAudioRef.current.pause()
      playbackAudioRef.current = null
    }
  }

  async function handleRecordButton() {
    if (status === STATUS.uploading || status === STATUS.playing) return

    if (status === STATUS.recording) {
      shouldSubmitRef.current = true
      stopRecording()
      return
    }

    await startRecording()
  }

  async function startRecording() {
    setErrorMessage('')
    setAnswerText('')
    setAsrText('')
    setSavedFilename('')
    stopPlayback()
    shouldSubmitRef.current = false

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      streamRef.current = stream

      const preferredTypes = [
        'audio/webm;codecs=opus',
        'audio/webm',
        'audio/mp4',
        'audio/ogg',
      ]
      const mimeType = preferredTypes.find((type) => MediaRecorder.isTypeSupported(type))
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream)

      chunksRef.current = []
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data)
        }
      }

      recorder.onstop = async () => {
        stopStream()
        clearTimer()
        const blob = new Blob(chunksRef.current, {
          type: recorder.mimeType || 'audio/webm',
        })

        if (shouldSubmitRef.current) {
          await submitRecording(blob)
        } else {
          setStatus(STATUS.idle)
        }
      }

      mediaRecorderRef.current = recorder
      recorder.start()
      setSeconds(0)
      setStatus(STATUS.recording)
      timerRef.current = setInterval(() => {
        setSeconds((value) => value + 1)
      }, 1000)
    } catch (error) {
      setStatus(STATUS.error)
      setErrorMessage(
        error?.name === 'NotAllowedError'
          ? '麦克风权限被拒绝，请在浏览器中允许使用麦克风。'
          : '无法启动录音，请检查麦克风设备。',
      )
    }
  }

  function stopRecording() {
    const recorder = mediaRecorderRef.current
    if (recorder && recorder.state !== 'inactive') {
      recorder.stop()
    }
  }

  async function submitRecording(audioBlob) {
    setStatus(STATUS.uploading)
    setErrorMessage('')
    setAnswerText('')
    setAsrText('')
    setSavedFilename('')
    stopPlayback()

    try {
      const result = await requestMeetRecommend(audioBlob)
      const text = (result.text || '').trim()
      setAnswerText(text)
      setAsrText(result.asrText || '')
      setSavedFilename(result.filename || '')

      if (!text) {
        setStatus(STATUS.error)
        setErrorMessage('后端已返回，但没有可展示的回答。')
        return
      }

      let url = result.audioUrl
      if (!url && result.audioBlob) {
        if (playbackUrlRef.current) {
          URL.revokeObjectURL(playbackUrlRef.current)
        }
        url = URL.createObjectURL(result.audioBlob)
        playbackUrlRef.current = url
      }

      if (!url) {
        setStatus(STATUS.done)
        return
      }

      const audio = new Audio(url)
      playbackAudioRef.current = audio
      setStatus(STATUS.playing)
      audio.onended = () => {
        setStatus(STATUS.done)
        playbackAudioRef.current = null
      }
      audio.onerror = () => {
        setStatus(STATUS.done)
        setErrorMessage('文字已返回，但语音播放失败。')
        playbackAudioRef.current = null
      }
      await audio.play()
    } catch (error) {
      setStatus(STATUS.error)
      setErrorMessage(error.message || '请求后端失败，请稍后重试。')
    }
  }

  const { title, hint } = getStatusCopy(status, seconds)
  const activeStep = getActiveStep(status)
  const busy = status === STATUS.uploading || status === STATUS.playing

  return (
    <div className="viewport">
      <div className="shell">
        <header className="topbar">
          <h1 className="brand">相会点</h1>
          <p className="tagline">说出你和朋友的位置，我会推荐一个相遇的地方。</p>
        </header>

        <div className="layout">
          <section className="card card-input">
            <p className="eyebrow">语音会面助手</p>
            <h2 className="prompt">对着麦克风说一句「我在… 朋友在…」</h2>
            <p className="desc">
              录音后会走完：百炼识别 → DeepSeek 抽位置 → 高德 MCP 推荐 → DeepSeek 生成回答 → 百炼 TTS 播报。
            </p>

            <div className="steps" aria-label="处理步骤">
              {STEPS.map((step, index) => (
                <span
                  key={step}
                  className={`step ${index === activeStep ? 'step-active' : ''} ${index < activeStep ? 'step-done' : ''}`}
                >
                  {step}
                </span>
              ))}
            </div>

            <div className="recorder">
              <button
                type="button"
                className={`record-btn ${status === STATUS.recording ? 'record-btn-live' : ''}`}
                onClick={handleRecordButton}
                disabled={busy}
                aria-label={status === STATUS.recording ? '停止录音并发送' : '开始录音'}
              >
                <span className="record-dot" />
              </button>

              <div className="recorder-copy">
                <p className="recorder-title">{title}</p>
                <p className="recorder-hint">{hint}</p>
              </div>
            </div>
          </section>

          <section className="card card-result" aria-live="polite">
            <h2 className="result-title">这一轮结果</h2>
            <p className="result-subtitle">右侧展示最终推荐文案；有语音时会自动朗读</p>

            {errorMessage ? (
              <p className="result-error">{errorMessage}</p>
            ) : null}

            {answerText ? (
              <div className="asr-box">
                <p className="asr-label">推荐回答</p>
                <p className="result-answer">{answerText}</p>
                {asrText ? <p className="asr-meta">ASR原文：{asrText}</p> : null}
                {savedFilename ? <p className="asr-meta">录音文件：{savedFilename}</p> : null}
              </div>
            ) : null}

            {!errorMessage && !answerText ? (
              <p className="result-empty">
                {status === STATUS.uploading
                  ? '正在处理整条链路（识别 / 抽槽 / 高德 / 回答 / 语音），请稍候…'
                  : '还没有内容。录一段位置描述后，推荐文字和语音会出现在这里。'}
              </p>
            ) : null}
          </section>
        </div>
      </div>
    </div>
  )
}

function getActiveStep(status) {
  switch (status) {
    case STATUS.recording:
      return 0
    case STATUS.uploading:
      return 3
    case STATUS.playing:
      return 4
    case STATUS.done:
      return 4
    default:
      return -1
  }
}

function getStatusCopy(status, seconds) {
  switch (status) {
    case STATUS.recording:
      return {
        title: '录音中…',
        hint: `已录制 ${formatSeconds(seconds)}，再次点击结束并上传`,
      }
    case STATUS.uploading:
      return {
        title: '处理中…',
        hint: '识别、抽槽、高德推荐、生成回答并合成语音',
      }
    case STATUS.playing:
      return {
        title: '正在播报',
        hint: '右侧可同步查看推荐文字',
      }
    case STATUS.done:
      return {
        title: '本轮完成',
        hint: '可再录一段继续测试',
      }
    case STATUS.error:
      return {
        title: '出错了',
        hint: '点击橙色按钮重新录音试试',
      }
    default:
      return {
        title: '准备就绪',
        hint: '点击橙色按钮开始录音',
      }
  }
}

function formatSeconds(total) {
  const minutes = String(Math.floor(total / 60)).padStart(2, '0')
  const secs = String(total % 60).padStart(2, '0')
  return `${minutes}:${secs}`
}
