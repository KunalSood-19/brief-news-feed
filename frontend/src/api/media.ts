import { api } from './client'
import type { MediaOut } from '@/types'

export const mediaApi = {
  async upload(file: File, purpose: 'POST' | 'AVATAR'): Promise<MediaOut> {
    const form = new FormData()
    form.append('file', file)
    form.append('purpose', purpose)
    const { data } = await api.post<MediaOut>('/media', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 30000,
    })
    return data
  },

  async remove(mediaId: string): Promise<void> {
    await api.delete(`/media/${mediaId}`)
  },
}
