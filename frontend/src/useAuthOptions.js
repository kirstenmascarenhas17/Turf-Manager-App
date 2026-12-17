import { useEffect, useState } from 'react'
import { api } from './shared'

export function useAuthOptions() {
  const [options, setOptions] = useState(null)
  useEffect(() => {
    const controller = new AbortController()
    api('/auth/options', { signal: controller.signal }).then(setOptions).catch(() => {})
    return () => controller.abort()
  }, [])
  return options
}
