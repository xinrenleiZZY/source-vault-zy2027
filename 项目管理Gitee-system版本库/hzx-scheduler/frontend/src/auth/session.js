import { ref } from 'vue'
import { getCurrentUser } from '../api'

export const currentUser = ref(null)

export async function ensureCurrentUser(force = false) {
  if (currentUser.value && !force) return currentUser.value
  currentUser.value = await getCurrentUser()
  return currentUser.value
}

export function clearCurrentUser() {
  currentUser.value = null
}
