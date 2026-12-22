import { createHashHistory, createRootRoute, createRoute, createRouter, Outlet, redirect } from '@tanstack/react-router'
import { AppShell } from '@/components/AppShell'
import { ChatPage } from '@/pages/Chat'
import { LanggananPage } from '@/pages/Langganan'
import { LoginPage } from '@/pages/Login'
import { MemoriPage } from '@/pages/Memori'
import { MuhasabahDetailPage, MuhasabahPage } from '@/pages/Muhasabah'
import { NotFoundPage } from '@/pages/NotFound'
import { RujukanPage } from '@/pages/Rujukan'
import { SourcePage } from '@/pages/Source'
import { VerifyPage } from '@/pages/Verify'

const rootRoute = createRootRoute({
  component: () => <Outlet />,
  notFoundComponent: NotFoundPage,
})

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  beforeLoad: () => {
    throw redirect({ to: '/app/chat' })
  },
})

const loginRoute = createRoute({ getParentRoute: () => rootRoute, path: '/login', component: LoginPage })
const verifyRoute = createRoute({ getParentRoute: () => rootRoute, path: '/verify', component: VerifyPage })

const appRoute = createRoute({ getParentRoute: () => rootRoute, path: '/app', component: AppShell })

const appIndexRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/',
  beforeLoad: () => {
    throw redirect({ to: '/app/chat' })
  },
})

const chatRoute = createRoute({ getParentRoute: () => appRoute, path: '/chat', component: ChatPage })
const chatSessionRoute = createRoute({ getParentRoute: () => appRoute, path: '/chat/$sessionId', component: ChatPage })
const rujukanRoute = createRoute({ getParentRoute: () => appRoute, path: '/rujukan', component: RujukanPage })
const sourceRoute = createRoute({ getParentRoute: () => appRoute, path: '/sumber/$sourceId', component: SourcePage })
const muhasabahRoute = createRoute({ getParentRoute: () => appRoute, path: '/muhasabah', component: MuhasabahPage })
const muhasabahDetailRoute = createRoute({ getParentRoute: () => appRoute, path: '/muhasabah/$id', component: MuhasabahDetailPage })
const memoriRoute = createRoute({ getParentRoute: () => appRoute, path: '/memori', component: MemoriPage })
const langgananRoute = createRoute({ getParentRoute: () => appRoute, path: '/langganan', component: LanggananPage })

const routeTree = rootRoute.addChildren([
  indexRoute,
  loginRoute,
  verifyRoute,
  appRoute.addChildren([
    appIndexRoute,
    chatRoute,
    chatSessionRoute,
    rujukanRoute,
    sourceRoute,
    muhasabahRoute,
    muhasabahDetailRoute,
    memoriRoute,
    langgananRoute,
  ]),
])

export const router = createRouter({
  routeTree,
  history: createHashHistory(),
  defaultPreload: 'intent',
  scrollRestoration: true,
})

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router
  }
}
