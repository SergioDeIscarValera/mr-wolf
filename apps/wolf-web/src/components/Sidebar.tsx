import { useState } from 'react'
import { Archive, type Shelf } from '@/components/Archive'
import { type Asking, Confirm } from '@/components/Confirm'
import { Icon, type SymbolName } from '@/components/Icon'
import { Name } from '@/components/Name'
import { Account } from '@/components/people/Account'
import { Share } from '@/components/people/Share'
import { ProjectGroup } from '@/components/ProjectGroup'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import type { Project, SessionInfo } from '@/contracts.gen'
import { useOrder } from '@/hooks/useOrder'
import { nameOf, usePeople } from '@/hooks/usePeople'
import { pinnedFirst, usePins } from '@/hooks/usePins'
import { useStored } from '@/hooks/useStored'
import { type Order, ORDERS, alphabet, ordered } from '@/lib/order'
import { cn } from '@/lib/utils'
import { t } from '@/lib/i18n'
import { placeOf } from '@/lib/place'

/** What takes the place of a chat: the scheduled jobs, what the agents did, the machine now, or how it is set. */
export type Board = 'jobs' | 'analytics' | 'health' | 'settings'

interface Props {
  /** On a narrow screen it is a drawer: whether it is out. A wide one always shows it. */
  open: boolean
  /** Put away on a wide screen, where it otherwise always stands. */
  folded?: boolean
  projects: Project[]
  /** Every open session, the last one touched first: pinned ones aside, how a project lists them. */
  sessions: SessionInfo[]
  selected?: string
  /** How many jobs are scheduled, and which board, if any, is what is being looked at. */
  jobs: number
  board?: Board
  onBoard: (board: Board) => void
  /** The pointer or the focus is on a board that comes late: it is about to be asked for. */
  onReach: (board: Exclude<Board, 'jobs'>) => void
  onSelect: (id: string) => void
  onOpen: (project: string) => void
  /** Left out where a call cannot be held. */
  onCall?: (project: string) => void
  onClose: (id: string) => void
  onCreate: (name: string) => void
  /** Says whether the project took the name. */
  onRename: (name: string, next: string) => Promise<boolean>
  onDelete: (name: string) => void
  onArchive: (name: string, archived: boolean) => void
  onRenameSession: (id: string, title: string) => void
  onArchiveSession: (id: string, archived: boolean) => void
  /** Whether this device gets notices, and the way to say so. */
  noticed: boolean
  onNotices: () => void
  /** Left out where the deployment has no login. */
  onLogout?: () => void
}

/** The projects, each with the sessions working in it: where a job is found or started. */
export function Sidebar({ open, folded, projects, sessions, selected, onSelect, onOpen, onClose, ...on }: Props) {
  const { jobs, board, onBoard, onReach } = on
  const [filter, setFilter] = useState('')
  const [making, setMaking] = useState(false)
  // A project shows its sessions unless it was folded, and hides an empty list unless unfolded.
  const [toggled, setToggled] = useStored<Record<string, boolean>>('wolf.sidebar.projects', {})
  const [asking, setAsking] = useState<Asking>()
  const { me } = usePeople()
  const [account, setAccount] = useState(false)
  const [sharing, setSharing] = useState<string>()
  const shared = projects.find(({ name }) => name === sharing)
  const mine = new Set(projects.filter(({ owner }) => !me || owner === me.id).map(({ name }) => name))
  const { pins, toggle, rename: repin } = usePins()
  const { ordering, sortBy, move, rename: replace } = useOrder()
  /** What this browser keeps of a project goes by its name, so it follows it to the new one. */
  const rename = async (name: string, next: string) => {
    if (!(await on.onRename(name, next))) return
    repin(name, next)
    replace(name, next)
    setToggled(({ [name]: was, ...rest }) => (was === undefined ? rest : { ...rest, [next]: was }))
  }

  const wanted = filter.trim().toLowerCase()
  const found = (text?: string | null) => Boolean(text?.toLowerCase().includes(wanted))
  const active = projects.filter(({ archived }) => !archived)
  const working = new Set(active.map(({ name }) => name))
  const listed = ordered(
    active.map((project) => ({
      name: project.name,
      project,
      pinned: pins.projects.includes(project.name),
      sessions: sessions
        .filter((session) => session.project === project.name && !session.archived)
        .sort(pinnedFirst(({ id }) => pins.sessions.includes(id))),
    })),
    ordering.by,
    ordering.manual,
  )
  // Moved by hand among what is found, a project keeps its place among all the others.
  const all = listed.map(({ name }) => name)
  const groups = listed.filter(({ name, sessions }) => found(name) || sessions.some(({ title }) => found(title)))
  const byProject = (one: Shelf, other: Shelf) => alphabet.compare(one.project, other.project)
  const shelves: Shelf[] = [
    ...projects
      .filter(({ archived }) => archived)
      .map(({ name }) => ({ project: name, archived: true, sessions: sessions.filter(({ project }) => project === name) }))
      .filter(({ project, sessions }) => found(project) || sessions.some(({ title }) => found(title)))
      .sort(byProject),
    ...[...working]
      .map((name) => ({
        project: name,
        archived: false,
        sessions: sessions.filter(
          ({ project, title, archived }) => archived && project === name && (found(project) || found(title)),
        ),
      }))
      .filter(({ sessions }) => sessions.length > 0)
      .sort(byProject),
  ]

  const askClose = (session: SessionInfo) =>
    setAsking({
      title: t('confirm.close.title'),
      body: t('confirm.close.body', { title: session.title ?? t('side.session.new'), name: placeOf(session) }),
      action: t('confirm.close.action'),
      onConfirm: () => onClose(session.id),
    })
  const askBin = (name: string) =>
    setAsking({
      title: t('confirm.bin.title', { name }),
      body: t('confirm.bin.body'),
      action: t('confirm.bin.action'),
      onConfirm: () => on.onDelete(name),
    })

  return (
    <nav
      aria-label={t('app.menu')}
      className={cn(
        'absolute inset-y-0 left-0 z-40 flex w-[min(20rem,86vw)] shrink-0 flex-col border-r bg-card pt-3 transition-transform duration-200 md:static md:w-72 md:translate-x-0',
        !open && '-translate-x-full',
        folded && 'md:hidden',
      )}
    >
      <label className="mx-2 mb-2 flex h-8 items-center gap-1.5 rounded-lg border border-input px-2 focus-within:border-ring/60 dark:bg-input/30">
        <Icon name="search" className="text-[1rem]! text-muted-foreground" />
        <input
          aria-label={t('side.find')}
          placeholder={t('side.find')}
          className="min-w-0 flex-1 bg-transparent text-base outline-none placeholder:text-muted-foreground md:text-xs"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
        />
      </label>

      <ul className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
        <BoardRow current={board === 'health'} icon="monitor_heart" label={t('health.title')} onReach={() => onReach('health')} onClick={() => onBoard('health')} />
        <BoardRow
          current={board === 'analytics'}
          icon="query_stats"
          label={t('analytics.title')}
          onReach={() => onReach('analytics')}
          onClick={() => onBoard('analytics')}
        />
        <BoardRow
          current={board === 'jobs'}
          icon="schedule"
          label={t('jobs.title')}
          aria={t('jobs.count', { count: jobs })}
          count={jobs}
          onClick={() => onBoard('jobs')}
        />
        <li className="flex items-center rounded-md hover:bg-accent focus-within:bg-accent">
          {making ? (
            <Name
              label={t('side.project.name')}
              onDone={() => setMaking(false)}
              onName={(name) => {
                on.onCreate(name)
                setMaking(false)
              }}
            />
          ) : (
            <button
              className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left text-primary outline-none pointer-coarse:py-2.5"
              onClick={() => setMaking(true)}
            >
              <Icon name="add" className="text-[1.125rem]!" />
              {t('side.project.new')}
            </button>
          )}
          {!making && (
            <Select value={ordering.by} onValueChange={(by) => sortBy(by as Order, all)}>
              <SelectTrigger
                aria-label={t('side.order')}
                title={t('side.order')}
                className="h-7! shrink-0 gap-1 border-transparent bg-transparent! px-1.5 text-xs text-muted-foreground hover:text-foreground"
              >
                <Icon name="sort" className="text-[1rem]!" />
                <SelectValue />
              </SelectTrigger>
              <SelectContent position="popper" align="end">
                {ORDERS.map((by) => (
                  <SelectItem key={by} value={by}>
                    {t(`side.order.${by}`)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
        </li>
        {groups.map(({ name, project, pinned, sessions }, index) => (
          <ProjectGroup
            key={name}
            project={project}
            move={
              ordering.by === 'manual'
                ? {
                    up: index > 0 ? () => move(all, name, groups[index - 1].name) : undefined,
                    down: index < groups.length - 1 ? () => move(all, name, groups[index + 1].name) : undefined,
                    onto: (dragged) => move(all, dragged, name),
                  }
                : undefined
            }
            sessions={sessions}
            open={wanted ? true : (toggled[name] ?? sessions.length > 0)}
            pinned={pinned}
            pinnedSessions={pins.sessions}
            selected={selected}
            onPin={() => toggle('projects', name)}
            onPinSession={(id) => toggle('sessions', id)}
            onRenameSession={on.onRenameSession}
            onArchiveSession={(id) => on.onArchiveSession(id, true)}
            onToggle={() => setToggled((held) => ({ ...held, [name]: !(held[name] ?? sessions.length > 0) }))}
            onSelect={onSelect}
            onOpen={() => {
              setToggled((held) => ({ ...held, [name]: true }))
              onOpen(name)
            }}
            onCall={on.onCall && (() => on.onCall?.(name))}
            onClose={askClose}
            onRename={(next) => void rename(name, next)}
            onArchive={() => on.onArchive(name, true)}
            onDelete={() => askBin(name)}
            onShare={() => setSharing(name)}
          />
        ))}
        <Archive
          shelves={shelves}
          mine={mine}
          unfolded={Boolean(wanted)}
          selected={selected}
          onSelect={onSelect}
          onRestore={(name) => on.onArchive(name, false)}
          onDelete={askBin}
          onRestoreSession={(id) => on.onArchiveSession(id, false)}
          onClose={askClose}
        />
        {groups.length === 0 && shelves.length === 0 && (
          <li className="px-2 py-1.5 text-xs text-muted-foreground">
            {projects.length === 0 ? t('side.none') : t('side.nothing', { filter: filter.trim() })}
          </li>
        )}
      </ul>
      <div className="border-t p-2 pb-[max(0.5rem,env(safe-area-inset-bottom))]">
        <FootRow icon={on.noticed ? 'notifications' : 'notifications_off'} label={t('notices.title')} onClick={on.onNotices} />
        <FootRow
          icon="settings"
          label={t('settings.title')}
          current={board === 'settings'}
          onReach={() => onReach('settings')}
          onClick={() => onBoard('settings')}
        />
        {me && <FootRow icon="account_circle" label={nameOf(me)} hint={t('people.account')} onClick={() => setAccount(true)} />}
        {on.onLogout && <FootRow icon="logout" label={t('app.logout')} onClick={on.onLogout} />}
      </div>
      <Confirm asking={asking} onDone={() => setAsking(undefined)} />
      {account && <Account onClose={() => setAccount(false)} />}
      {shared && <Share project={shared} onClose={() => setSharing(undefined)} />}
    </nav>
  )
}

interface FootRowProps {
  icon: SymbolName
  label: string
  hint?: string
  current?: boolean
  onReach?: () => void
  onClick: () => void
}

function FootRow({ icon, label, hint, current, onReach, onClick }: FootRowProps) {
  return (
    <button
      title={hint}
      aria-label={hint && `${hint}: ${label}`}
      aria-current={current}
      className={cn(
        'flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:py-2.5',
        current && 'bg-accent text-foreground',
      )}
      onPointerEnter={onReach}
      onFocus={onReach}
      onClick={onClick}
    >
      <Icon name={icon} className="text-[1.125rem]!" />
      <span className="truncate">{label}</span>
    </button>
  )
}

interface BoardRowProps {
  current: boolean
  icon: SymbolName
  label: string
  aria?: string
  count?: number
  onReach?: () => void
  onClick: () => void
}

function BoardRow({ current, icon, label, aria, count, onReach, onClick }: BoardRowProps) {
  return (
    <li className={cn('flex items-center rounded-md hover:bg-accent focus-within:bg-accent', current && 'bg-accent')}>
      <button
        aria-current={current}
        aria-label={aria}
        className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left outline-none pointer-coarse:py-2.5"
        onPointerEnter={onReach}
        onFocus={onReach}
        onClick={onClick}
      >
        <Icon name={icon} className="text-[1.125rem]! text-muted-foreground" />
        {label}
        {Boolean(count) && <span className="ml-auto text-xs text-muted-foreground tabular-nums">{count}</span>}
      </button>
    </li>
  )
}
