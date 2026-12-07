// Sample-data keys. They only work against the in-browser sample backend. This file is small on purpose: the shell and
// the session import it, and the sample world itself loads on demand.
import type { Role } from '../api/types'

export const DEMO_KEYS: Record<Role, string> = {
  union_qa: 'demo-key-union-qa',
  dcs_secretary: 'demo-key-secretary',
  lab: 'demo-key-lab',
  device: 'demo-key-device',
}
