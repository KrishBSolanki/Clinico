// Menu definition. Roles here only shape the UI; the server enforces permissions.
export interface NavItem {
  key: string
  label: string
  icon: string
  path: string
  roles: string[]
  feature?: string
  shortcut?: string
}

export const NAV: NavItem[] = [
  { key: 'dashboard', label: 'Dashboard', icon: 'dashboard', path: '/', roles: [], shortcut: 'g d' },
  {
    key: 'appointments',
    label: 'Appointments',
    icon: 'calendar',
    path: '/appointments',
    roles: ['Receptionist', 'Doctor', 'Nurse'],
    shortcut: 'g a',
  },
  {
    key: 'reception',
    label: 'Reception',
    icon: 'door',
    path: '/reception',
    roles: ['Receptionist', 'Nurse'],
    shortcut: 'g r',
  },
  {
    key: 'patients',
    label: 'Patients',
    icon: 'users',
    path: '/patients',
    roles: ['Receptionist', 'Doctor', 'Nurse', 'Lab Technician', 'Pharmacist', 'Clinic Accountant'],
    shortcut: 'g p',
  },
  { key: 'consult', label: 'Consultation', icon: 'stethoscope', path: '/consult', roles: ['Doctor'], shortcut: 'g c' },
  {
    key: 'billing',
    label: 'Billing',
    icon: 'billing',
    path: '/billing',
    roles: ['Receptionist', 'Clinic Accountant'],
    shortcut: 'g b',
  },
  { key: 'pharmacy', label: 'Pharmacy', icon: 'pill', path: '/pharmacy', roles: ['Pharmacist'], feature: 'pharmacy' },
  { key: 'lab', label: 'Lab', icon: 'flask', path: '/lab', roles: ['Lab Technician', 'Doctor'], feature: 'lab' },
  {
    key: 'reports',
    label: 'Reports',
    icon: 'chart',
    path: '/reports',
    roles: ['Clinic Accountant', 'Receptionist', 'Doctor'],
  },
  { key: 'master-ui', label: 'Master UI', icon: 'palette', path: '/master-ui', roles: ['Clinic Admin'] },
  { key: 'settings', label: 'Settings', icon: 'settings', path: '/settings', roles: ['Clinic Admin'] },
]

export function visibleNav(
  hasRole: (...r: string[]) => boolean,
  feature: (f: string) => boolean,
  hidden: Set<string>,
): NavItem[] {
  return NAV.filter(
    (n) =>
      !hidden.has(n.key) && (n.feature ? feature(n.feature) : true) && (n.roles.length === 0 || hasRole(...n.roles)),
  )
}
