# BTP SaaS — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construire un SaaS MVP de pointage et gestion de chantiers pour artisans et PME BTP françaises, avec deux rôles (Patron/Ouvrier) et export PDF des récapitulatifs.

**Architecture:** Application Next.js App Router. Le patron s'authentifie via email/password (NextAuth v5, JWT). Les ouvriers pointent via un lien tokenisé unique (`/clock?token=xxx`) — aucun compte requis. Les heures sont stockées dans PostgreSQL via Prisma et agrégées côté serveur pour les rapports.

**Tech Stack:** Next.js 15 · TypeScript · Prisma + PostgreSQL (Neon) · NextAuth.js v5 · TailwindCSS · Stripe · @react-pdf/renderer · Jest + ts-jest

---

## File Map

### Créés
- `prisma/schema.prisma`
- `lib/prisma.ts` — singleton Prisma client
- `lib/auth.ts` — config NextAuth v5
- `lib/rbac.ts` — requirePatron()
- `lib/reports.ts` — calculateTotalHours(), groupLogsByProject(), groupLogsByUser()
- `middleware.ts` — protection routes dashboard
- `types/next-auth.d.ts` — extension types session
- `app/layout.tsx`
- `app/page.tsx` — landing + pricing
- `app/(auth)/login/page.tsx`
- `app/(auth)/register/page.tsx`
- `app/api/auth/[...nextauth]/route.ts`
- `app/api/register/route.ts`
- `app/api/projects/route.ts`
- `app/api/team/route.ts`
- `app/api/clock/route.ts`
- `app/api/reports/[period]/route.ts`
- `app/api/stripe/checkout/route.ts`
- `app/api/stripe/webhook/route.ts`
- `app/dashboard/layout.tsx`
- `app/dashboard/page.tsx`
- `app/dashboard/projects/page.tsx`
- `app/dashboard/team/page.tsx`
- `app/dashboard/reports/page.tsx`
- `app/clock/page.tsx` — pointage ouvrier (PWA)
- `app/manifest.ts`
- `components/WeekPlanning.tsx`
- `components/ReportPDF.tsx`
- `__tests__/lib/reports.test.ts`
- `__tests__/api/clock.test.ts`
- `__tests__/api/projects.test.ts`

---

### Task 1: Initialiser le projet

**Files:**
- Create: `btp-saas/` (répertoire racine)
- Create: `btp-saas/jest.config.ts`
- Create: `btp-saas/.env.local`

- [ ] **Étape 1 : Créer l'application Next.js**

```bash
cd /c/Users/EloneLEVY
npx create-next-app@latest btp-saas --typescript --tailwind --app --no-src-dir --import-alias "@/*" --eslint
cd btp-saas
```

- [ ] **Étape 2 : Installer les dépendances**

```bash
npm install @prisma/client next-auth@beta bcryptjs stripe @react-pdf/renderer
npm install -D prisma @types/bcryptjs jest @types/jest ts-jest
```

- [ ] **Étape 3 : Initialiser Prisma**

```bash
npx prisma init --datasource-provider postgresql
```

- [ ] **Étape 4 : Créer `jest.config.ts`**

```ts
import type { Config } from 'jest'

const config: Config = {
  preset: 'ts-jest',
  testEnvironment: 'node',
  moduleNameMapper: {
    '^@/(.*)$': '<rootDir>/$1',
  },
}

export default config
```

- [ ] **Étape 5 : Créer `.env.local`**

```env
DATABASE_URL="postgresql://USER:PASSWORD@HOST/btp-saas?sslmode=require"
NEXTAUTH_SECRET="generer-avec-openssl-rand-base64-32"
NEXTAUTH_URL="http://localhost:3000"
STRIPE_SECRET_KEY="sk_test_..."
STRIPE_WEBHOOK_SECRET="whsec_..."
STRIPE_PRO_PRICE_ID="price_..."
```

Note : Créer une base PostgreSQL gratuite sur https://neon.tech, copier l'URL de connexion dans `DATABASE_URL`.

- [ ] **Étape 6 : Commit**

```bash
git init
git add .
git commit -m "chore: init projet btp-saas"
```

---

### Task 2: Schéma Prisma + migration

**Files:**
- Modify: `prisma/schema.prisma`

- [ ] **Étape 1 : Remplacer `prisma/schema.prisma`**

```prisma
generator client {
  provider = "prisma-client-js"
}

datasource db {
  provider = "postgresql"
  url      = env("DATABASE_URL")
}

model Company {
  id        String    @id @default(cuid())
  name      String
  plan      Plan      @default(FREE)
  users     User[]
  projects  Project[]
  createdAt DateTime  @default(now())
}

model User {
  id          String       @id @default(cuid())
  email       String?      @unique
  password    String?
  name        String
  workerToken String?      @unique
  role        Role
  company     Company      @relation(fields: [companyId], references: [id], onDelete: Cascade)
  companyId   String
  timeLogs    TimeLog[]
  assignments Assignment[]
  createdAt   DateTime     @default(now())
}

model Project {
  id          String        @id @default(cuid())
  name        String
  address     String?
  status      ProjectStatus @default(EN_COURS)
  company     Company       @relation(fields: [companyId], references: [id], onDelete: Cascade)
  companyId   String
  assignments Assignment[]
  timeLogs    TimeLog[]
  startDate   DateTime?
  endDate     DateTime?
  createdAt   DateTime      @default(now())
}

model Assignment {
  id        String   @id @default(cuid())
  user      User     @relation(fields: [userId], references: [id], onDelete: Cascade)
  userId    String
  project   Project  @relation(fields: [projectId], references: [id], onDelete: Cascade)
  projectId String
  date      DateTime

  @@unique([userId, projectId, date])
}

model TimeLog {
  id        String    @id @default(cuid())
  user      User      @relation(fields: [userId], references: [id], onDelete: Cascade)
  userId    String
  project   Project   @relation(fields: [projectId], references: [id], onDelete: Cascade)
  projectId String
  clockIn   DateTime
  clockOut  DateTime?
  date      DateTime
  createdAt DateTime  @default(now())
}

enum Role {
  PATRON
  OUVRIER
}

enum ProjectStatus {
  EN_COURS
  TERMINE
}

enum Plan {
  FREE
  PRO
}
```

- [ ] **Étape 2 : Lancer la migration**

```bash
npx prisma migrate dev --name init
```

Expected : `Your database is now in sync with your schema.`

- [ ] **Étape 3 : Vérifier avec Prisma Studio**

```bash
npx prisma studio
```

Ouvrir http://localhost:5555 — vérifier que Company, User, Project, Assignment, TimeLog sont visibles.

- [ ] **Étape 4 : Commit**

```bash
git add prisma/
git commit -m "feat: schema prisma + migration init"
```

---

### Task 3: Auth (lib/prisma, lib/auth, login, register)

**Files:**
- Create: `lib/prisma.ts`
- Create: `lib/auth.ts`
- Create: `lib/rbac.ts`
- Create: `types/next-auth.d.ts`
- Create: `app/api/auth/[...nextauth]/route.ts`
- Create: `app/api/register/route.ts`
- Create: `app/(auth)/login/page.tsx`
- Create: `app/(auth)/register/page.tsx`

- [ ] **Étape 1 : Créer `lib/prisma.ts`**

```ts
import { PrismaClient } from '@prisma/client'

const globalForPrisma = globalThis as unknown as { prisma: PrismaClient }

export const prisma = globalForPrisma.prisma ?? new PrismaClient()

if (process.env.NODE_ENV !== 'production') globalForPrisma.prisma = prisma
```

- [ ] **Étape 2 : Créer `lib/auth.ts`**

```ts
import NextAuth from 'next-auth'
import Credentials from 'next-auth/providers/credentials'
import bcrypt from 'bcryptjs'
import { prisma } from './prisma'

export const { handlers, auth, signIn, signOut } = NextAuth({
  providers: [
    Credentials({
      credentials: {
        email: { label: 'Email', type: 'email' },
        password: { label: 'Mot de passe', type: 'password' },
      },
      async authorize(credentials) {
        if (!credentials?.email || !credentials?.password) return null
        const user = await prisma.user.findUnique({
          where: { email: credentials.email as string },
        })
        if (!user?.password) return null
        const valid = await bcrypt.compare(
          credentials.password as string,
          user.password
        )
        if (!valid) return null
        return {
          id: user.id,
          name: user.name,
          email: user.email,
          role: user.role,
          companyId: user.companyId,
        }
      },
    }),
  ],
  callbacks: {
    async jwt({ token, user }) {
      if (user) {
        token.role = (user as any).role
        token.companyId = (user as any).companyId
      }
      return token
    },
    async session({ session, token }) {
      if (session.user) {
        (session.user as any).role = token.role
        ;(session.user as any).companyId = token.companyId
      }
      return session
    },
  },
  session: { strategy: 'jwt' },
  pages: { signIn: '/login' },
})
```

- [ ] **Étape 3 : Créer `lib/rbac.ts`**

```ts
import { auth } from './auth'
import { NextResponse } from 'next/server'

export async function requirePatron() {
  const session = await auth()
  if (!session?.user) {
    return {
      error: NextResponse.json({ error: 'Non authentifié' }, { status: 401 }),
      session: null,
    }
  }
  if ((session.user as any).role !== 'PATRON') {
    return {
      error: NextResponse.json({ error: 'Accès refusé' }, { status: 403 }),
      session: null,
    }
  }
  return { error: null, session }
}
```

- [ ] **Étape 4 : Créer `types/next-auth.d.ts`**

```ts
import { DefaultSession } from 'next-auth'

declare module 'next-auth' {
  interface Session {
    user: {
      role: 'PATRON' | 'OUVRIER'
      companyId: string
    } & DefaultSession['user']
  }
}
```

- [ ] **Étape 5 : Créer `app/api/auth/[...nextauth]/route.ts`**

```ts
import { handlers } from '@/lib/auth'
export const { GET, POST } = handlers
```

- [ ] **Étape 6 : Créer `app/api/register/route.ts`**

```ts
import { NextResponse } from 'next/server'
import bcrypt from 'bcryptjs'
import { prisma } from '@/lib/prisma'

export async function POST(req: Request) {
  const { name, email, password, companyName } = await req.json()
  if (!name || !email || !password || !companyName) {
    return NextResponse.json({ error: 'Champs manquants' }, { status: 400 })
  }

  const existing = await prisma.user.findUnique({ where: { email } })
  if (existing) {
    return NextResponse.json({ error: 'Email déjà utilisé' }, { status: 409 })
  }

  const hashed = await bcrypt.hash(password, 12)
  const company = await prisma.company.create({ data: { name: companyName } })
  const user = await prisma.user.create({
    data: { name, email, password: hashed, role: 'PATRON', companyId: company.id },
  })

  return NextResponse.json({ id: user.id }, { status: 201 })
}
```

- [ ] **Étape 7 : Créer `app/(auth)/login/page.tsx`**

```tsx
'use client'
import { signIn } from 'next-auth/react'
import { useState } from 'react'
import { useRouter } from 'next/navigation'

export default function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const router = useRouter()

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    const res = await signIn('credentials', {
      email,
      password,
      redirect: false,
    })
    if (res?.error) {
      setError('Email ou mot de passe incorrect')
    } else {
      router.push('/dashboard')
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center bg-gray-50">
      <form
        onSubmit={handleSubmit}
        className="bg-white p-8 rounded-xl shadow w-full max-w-sm space-y-4"
      >
        <h1 className="text-2xl font-bold text-gray-900">Connexion</h1>
        {error && <p className="text-red-600 text-sm">{error}</p>}
        <input
          type="email"
          placeholder="Email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="w-full border rounded-lg px-3 py-2 text-sm"
          required
        />
        <input
          type="password"
          placeholder="Mot de passe"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="w-full border rounded-lg px-3 py-2 text-sm"
          required
        />
        <button
          type="submit"
          className="w-full bg-orange-500 text-white rounded-lg py-2 text-sm font-medium hover:bg-orange-600"
        >
          Se connecter
        </button>
        <p className="text-center text-sm text-gray-500">
          Pas encore de compte ?{' '}
          <a href="/register" className="text-orange-500 hover:underline">
            S'inscrire
          </a>
        </p>
      </form>
    </main>
  )
}
```

- [ ] **Étape 8 : Créer `app/(auth)/register/page.tsx`**

```tsx
'use client'
import { useState } from 'react'
import { useRouter } from 'next/navigation'

export default function RegisterPage() {
  const [form, setForm] = useState({
    name: '',
    email: '',
    password: '',
    companyName: '',
  })
  const [error, setError] = useState('')
  const router = useRouter()

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    const res = await fetch('/api/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(form),
    })
    if (!res.ok) {
      const data = await res.json()
      setError(data.error ?? 'Erreur lors de l\'inscription')
    } else {
      router.push('/login')
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center bg-gray-50">
      <form
        onSubmit={handleSubmit}
        className="bg-white p-8 rounded-xl shadow w-full max-w-sm space-y-4"
      >
        <h1 className="text-2xl font-bold text-gray-900">Créer un compte</h1>
        {error && <p className="text-red-600 text-sm">{error}</p>}
        <input
          placeholder="Votre nom"
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          className="w-full border rounded-lg px-3 py-2 text-sm"
          required
        />
        <input
          placeholder="Nom de l'entreprise"
          value={form.companyName}
          onChange={(e) => setForm({ ...form, companyName: e.target.value })}
          className="w-full border rounded-lg px-3 py-2 text-sm"
          required
        />
        <input
          type="email"
          placeholder="Email"
          value={form.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })}
          className="w-full border rounded-lg px-3 py-2 text-sm"
          required
        />
        <input
          type="password"
          placeholder="Mot de passe"
          value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })}
          className="w-full border rounded-lg px-3 py-2 text-sm"
          required
        />
        <button
          type="submit"
          className="w-full bg-orange-500 text-white rounded-lg py-2 text-sm font-medium hover:bg-orange-600"
        >
          Créer mon compte
        </button>
      </form>
    </main>
  )
}
```

- [ ] **Étape 9 : Vérifier en dev**

```bash
npm run dev
```

- Ouvrir http://localhost:3000/register
- Créer un compte test (nom, email, mot de passe, entreprise)
- Se connecter sur http://localhost:3000/login → doit rediriger vers /dashboard (404 pour l'instant, c'est normal)

- [ ] **Étape 10 : Commit**

```bash
git add lib/ types/ app/api/auth/ app/api/register/ app/(auth)/
git commit -m "feat: auth NextAuth v5 + register/login pages"
```

---

### Task 4: Middleware (protection des routes)

**Files:**
- Create: `middleware.ts`

- [ ] **Étape 1 : Créer `middleware.ts`**

```ts
import { auth } from '@/lib/auth'
import { NextResponse } from 'next/server'

export default auth((req) => {
  const { pathname } = req.nextUrl

  const isProtected =
    pathname.startsWith('/dashboard') ||
    (pathname.startsWith('/api/') &&
      !pathname.startsWith('/api/auth') &&
      !pathname.startsWith('/api/clock') &&
      !pathname.startsWith('/api/register') &&
      !pathname.startsWith('/api/stripe/webhook'))

  if (isProtected && !req.auth) {
    if (pathname.startsWith('/api/')) {
      return NextResponse.json({ error: 'Non authentifié' }, { status: 401 })
    }
    return NextResponse.redirect(new URL('/login', req.url))
  }
})

export const config = {
  matcher: ['/dashboard/:path*', '/api/:path*'],
}
```

- [ ] **Étape 2 : Vérifier la redirection**

```bash
npm run dev
```

Ouvrir http://localhost:3000/dashboard en navigation privée → doit rediriger vers /login.

- [ ] **Étape 3 : Commit**

```bash
git add middleware.ts
git commit -m "feat: middleware protection routes dashboard"
```

---

### Task 5: lib/reports.ts (TDD)

**Files:**
- Create: `lib/reports.ts`
- Create: `__tests__/lib/reports.test.ts`

- [ ] **Étape 1 : Créer `__tests__/lib/reports.test.ts`**

```ts
import {
  calculateTotalHours,
  groupLogsByProject,
  groupLogsByUser,
} from '@/lib/reports'

const log1 = {
  userId: 'u1',
  projectId: 'p1',
  clockIn: new Date('2026-04-20T08:00:00'),
  clockOut: new Date('2026-04-20T17:00:00'),
}

const log2 = {
  userId: 'u2',
  projectId: 'p1',
  clockIn: new Date('2026-04-20T09:00:00'),
  clockOut: new Date('2026-04-20T18:30:00'),
}

const logOpen = {
  userId: 'u1',
  projectId: 'p2',
  clockIn: new Date('2026-04-21T08:00:00'),
  clockOut: null,
}

describe('calculateTotalHours', () => {
  it('calcule les heures pour un log complet', () => {
    expect(calculateTotalHours(log1)).toBe(9)
  })

  it('retourne 0 pour un log sans clockOut', () => {
    expect(calculateTotalHours(logOpen)).toBe(0)
  })

  it('calcule correctement les demi-heures', () => {
    expect(calculateTotalHours(log2)).toBe(9.5)
  })
})

describe('groupLogsByProject', () => {
  it('groupe les logs par projectId et somme les heures', () => {
    const result = groupLogsByProject([log1, log2, logOpen])
    expect(Object.keys(result)).toHaveLength(2)
    expect(result['p1'].totalHours).toBe(18.5)
    expect(result['p2'].totalHours).toBe(0)
  })
})

describe('groupLogsByUser', () => {
  it('groupe les logs par userId et somme les heures', () => {
    const result = groupLogsByUser([log1, log2, logOpen])
    expect(Object.keys(result)).toHaveLength(2)
    expect(result['u1'].totalHours).toBe(9)
    expect(result['u2'].totalHours).toBe(9.5)
  })
})
```

- [ ] **Étape 2 : Lancer les tests → doivent échouer**

```bash
npx jest __tests__/lib/reports.test.ts
```

Expected : `Cannot find module '@/lib/reports'`

- [ ] **Étape 3 : Créer `lib/reports.ts`**

```ts
type LogInput = {
  userId: string
  projectId: string
  clockIn: Date
  clockOut: Date | null
}

type GroupResult = {
  logs: LogInput[]
  totalHours: number
}

export function calculateTotalHours(log: LogInput): number {
  if (!log.clockOut) return 0
  return (log.clockOut.getTime() - log.clockIn.getTime()) / (1000 * 60 * 60)
}

export function groupLogsByProject(logs: LogInput[]): Record<string, GroupResult> {
  const groups: Record<string, GroupResult> = {}
  for (const log of logs) {
    if (!groups[log.projectId]) groups[log.projectId] = { logs: [], totalHours: 0 }
    groups[log.projectId].logs.push(log)
    groups[log.projectId].totalHours += calculateTotalHours(log)
  }
  return groups
}

export function groupLogsByUser(logs: LogInput[]): Record<string, GroupResult> {
  const groups: Record<string, GroupResult> = {}
  for (const log of logs) {
    if (!groups[log.userId]) groups[log.userId] = { logs: [], totalHours: 0 }
    groups[log.userId].logs.push(log)
    groups[log.userId].totalHours += calculateTotalHours(log)
  }
  return groups
}
```

- [ ] **Étape 4 : Lancer les tests → doivent passer**

```bash
npx jest __tests__/lib/reports.test.ts
```

Expected : `3 passed`

- [ ] **Étape 5 : Commit**

```bash
git add lib/reports.ts __tests__/lib/reports.test.ts
git commit -m "feat: lib/reports calcul heures + tests"
```

---

### Task 6: API /projects (TDD)

**Files:**
- Create: `app/api/projects/route.ts`
- Create: `__tests__/api/projects.test.ts`

- [ ] **Étape 1 : Créer `__tests__/api/projects.test.ts`**

```ts
jest.mock('@/lib/prisma', () => ({
  prisma: {
    project: {
      findMany: jest.fn(),
      create: jest.fn(),
      count: jest.fn(),
    },
    company: {
      findUnique: jest.fn(),
    },
  },
}))

jest.mock('@/lib/auth', () => ({
  auth: jest.fn(),
}))

import { GET, POST } from '@/app/api/projects/route'
import { prisma } from '@/lib/prisma'
import { auth } from '@/lib/auth'

const mockAuth = auth as jest.MockedFunction<typeof auth>

const patronSession = {
  user: { id: 'u1', role: 'PATRON', companyId: 'c1' },
  expires: '2027-01-01',
}

beforeEach(() => jest.clearAllMocks())

describe('GET /api/projects', () => {
  it('retourne les projets de la company', async () => {
    mockAuth.mockResolvedValue(patronSession as any)
    ;(prisma.project.findMany as jest.Mock).mockResolvedValue([
      { id: 'p1', name: 'Rénovation Dupont', status: 'EN_COURS' },
    ])

    const res = await GET(new Request('http://localhost/api/projects'))
    const data = await res.json()

    expect(res.status).toBe(200)
    expect(data).toHaveLength(1)
  })

  it('retourne 401 si non authentifié', async () => {
    mockAuth.mockResolvedValue(null as any)
    const res = await GET(new Request('http://localhost/api/projects'))
    expect(res.status).toBe(401)
  })
})

describe('POST /api/projects', () => {
  it('crée un projet sur plan PRO', async () => {
    mockAuth.mockResolvedValue(patronSession as any)
    ;(prisma.company.findUnique as jest.Mock).mockResolvedValue({ plan: 'PRO' })
    ;(prisma.project.create as jest.Mock).mockResolvedValue({
      id: 'p1',
      name: 'Chantier Neuf',
      status: 'EN_COURS',
    })

    const res = await POST(
      new Request('http://localhost/api/projects', {
        method: 'POST',
        body: JSON.stringify({ name: 'Chantier Neuf' }),
        headers: { 'Content-Type': 'application/json' },
      })
    )

    expect(res.status).toBe(201)
  })

  it('retourne 403 si plan FREE et déjà 1 projet', async () => {
    mockAuth.mockResolvedValue(patronSession as any)
    ;(prisma.company.findUnique as jest.Mock).mockResolvedValue({ plan: 'FREE' })
    ;(prisma.project.count as jest.Mock).mockResolvedValue(1)

    const res = await POST(
      new Request('http://localhost/api/projects', {
        method: 'POST',
        body: JSON.stringify({ name: 'Deuxième chantier' }),
        headers: { 'Content-Type': 'application/json' },
      })
    )

    expect(res.status).toBe(403)
  })
})
```

- [ ] **Étape 2 : Lancer les tests → doivent échouer**

```bash
npx jest __tests__/api/projects.test.ts
```

Expected : `Cannot find module '@/app/api/projects/route'`

- [ ] **Étape 3 : Créer `app/api/projects/route.ts`**

```ts
import { NextResponse } from 'next/server'
import { prisma } from '@/lib/prisma'
import { requirePatron } from '@/lib/rbac'

export async function GET() {
  const { error, session } = await requirePatron()
  if (error) return error

  const projects = await prisma.project.findMany({
    where: { companyId: (session!.user as any).companyId },
    orderBy: { createdAt: 'desc' },
  })

  return NextResponse.json(projects)
}

export async function POST(req: Request) {
  const { error, session } = await requirePatron()
  if (error) return error

  const companyId = (session!.user as any).companyId
  const { name, address, startDate, endDate } = await req.json()

  if (!name) {
    return NextResponse.json({ error: 'Nom requis' }, { status: 400 })
  }

  const company = await prisma.company.findUnique({ where: { id: companyId } })

  if (company?.plan === 'FREE') {
    const count = await prisma.project.count({ where: { companyId } })
    if (count >= 1) {
      return NextResponse.json(
        { error: 'Limite plan gratuit atteinte. Passez en Pro pour créer plus de chantiers.' },
        { status: 403 }
      )
    }
  }

  const project = await prisma.project.create({
    data: { name, address, startDate, endDate, companyId },
  })

  return NextResponse.json(project, { status: 201 })
}
```

- [ ] **Étape 4 : Lancer les tests → doivent passer**

```bash
npx jest __tests__/api/projects.test.ts
```

Expected : `4 passed`

- [ ] **Étape 5 : Commit**

```bash
git add app/api/projects/ __tests__/api/projects.test.ts
git commit -m "feat: API projects GET/POST + limite plan FREE"
```

---

### Task 7: API /team (gestion des ouvriers)

**Files:**
- Create: `app/api/team/route.ts`

- [ ] **Étape 1 : Créer `app/api/team/route.ts`**

```ts
import { NextResponse } from 'next/server'
import { prisma } from '@/lib/prisma'
import { requirePatron } from '@/lib/rbac'
import { randomUUID } from 'crypto'

export async function GET() {
  const { error, session } = await requirePatron()
  if (error) return error

  const workers = await prisma.user.findMany({
    where: {
      companyId: (session!.user as any).companyId,
      role: 'OUVRIER',
    },
    select: {
      id: true,
      name: true,
      workerToken: true,
      createdAt: true,
    },
    orderBy: { name: 'asc' },
  })

  return NextResponse.json(workers)
}

export async function POST(req: Request) {
  const { error, session } = await requirePatron()
  if (error) return error

  const companyId = (session!.user as any).companyId
  const { name } = await req.json()

  if (!name) {
    return NextResponse.json({ error: 'Nom requis' }, { status: 400 })
  }

  const company = await prisma.company.findUnique({ where: { id: companyId } })

  if (company?.plan === 'FREE') {
    const count = await prisma.user.count({
      where: { companyId, role: 'OUVRIER' },
    })
    if (count >= 3) {
      return NextResponse.json(
        { error: 'Limite plan gratuit (3 ouvriers). Passez en Pro.' },
        { status: 403 }
      )
    }
  }

  const worker = await prisma.user.create({
    data: {
      name,
      role: 'OUVRIER',
      companyId,
      workerToken: randomUUID(),
    },
    select: {
      id: true,
      name: true,
      workerToken: true,
    },
  })

  return NextResponse.json(worker, { status: 201 })
}

export async function DELETE(req: Request) {
  const { error, session } = await requirePatron()
  if (error) return error

  const { searchParams } = new URL(req.url)
  const workerId = searchParams.get('id')

  if (!workerId) {
    return NextResponse.json({ error: 'ID requis' }, { status: 400 })
  }

  const worker = await prisma.user.findUnique({ where: { id: workerId } })
  if (!worker || worker.companyId !== (session!.user as any).companyId) {
    return NextResponse.json({ error: 'Introuvable' }, { status: 404 })
  }

  await prisma.user.delete({ where: { id: workerId } })
  return NextResponse.json({ ok: true })
}
```

- [ ] **Étape 2 : Tester manuellement en dev**

```bash
npm run dev
```

Utiliser un client HTTP (ex. Bruno ou curl) après login :

```bash
# Créer un ouvrier (remplacer COOKIE par le cookie de session)
curl -X POST http://localhost:3000/api/team \
  -H "Content-Type: application/json" \
  -H "Cookie: COOKIE" \
  -d '{"name": "Jean Martin"}'
```

Expected : `{"id":"...","name":"Jean Martin","workerToken":"..."}`

- [ ] **Étape 3 : Commit**

```bash
git add app/api/team/
git commit -m "feat: API team GET/POST/DELETE ouvriers"
```

---

### Task 8: API /clock (TDD)

**Files:**
- Create: `app/api/clock/route.ts`
- Create: `__tests__/api/clock.test.ts`

- [ ] **Étape 1 : Créer `__tests__/api/clock.test.ts`**

```ts
jest.mock('@/lib/prisma', () => ({
  prisma: {
    user: { findUnique: jest.fn() },
    timeLog: {
      findFirst: jest.fn(),
      create: jest.fn(),
      update: jest.fn(),
    },
  },
}))

import { GET, POST } from '@/app/api/clock/route'
import { prisma } from '@/lib/prisma'

const worker = {
  id: 'u1',
  name: 'Jean Martin',
  role: 'OUVRIER',
  companyId: 'c1',
  workerToken: 'token-abc',
}

beforeEach(() => jest.clearAllMocks())

describe('GET /api/clock', () => {
  it('retourne l\'état actuel (pas de log actif)', async () => {
    ;(prisma.user.findUnique as jest.Mock).mockResolvedValue(worker)
    ;(prisma.timeLog.findFirst as jest.Mock).mockResolvedValue(null)

    const res = await GET(
      new Request('http://localhost/api/clock?token=token-abc')
    )
    const data = await res.json()

    expect(res.status).toBe(200)
    expect(data.status).toBe('idle')
    expect(data.worker.name).toBe('Jean Martin')
  })

  it('retourne status clocked-in si log actif', async () => {
    ;(prisma.user.findUnique as jest.Mock).mockResolvedValue(worker)
    ;(prisma.timeLog.findFirst as jest.Mock).mockResolvedValue({
      id: 'tl1',
      clockIn: new Date(),
      clockOut: null,
    })

    const res = await GET(
      new Request('http://localhost/api/clock?token=token-abc')
    )
    const data = await res.json()

    expect(data.status).toBe('clocked-in')
  })

  it('retourne 401 si token invalide', async () => {
    ;(prisma.user.findUnique as jest.Mock).mockResolvedValue(null)

    const res = await GET(
      new Request('http://localhost/api/clock?token=mauvais-token')
    )
    expect(res.status).toBe(401)
  })
})

describe('POST /api/clock — clock-in', () => {
  it('crée un TimeLog si idle', async () => {
    ;(prisma.user.findUnique as jest.Mock).mockResolvedValue(worker)
    ;(prisma.timeLog.findFirst as jest.Mock).mockResolvedValue(null)
    ;(prisma.timeLog.create as jest.Mock).mockResolvedValue({
      id: 'tl1',
      clockIn: new Date(),
      clockOut: null,
      projectId: 'p1',
    })

    const res = await POST(
      new Request('http://localhost/api/clock', {
        method: 'POST',
        body: JSON.stringify({ token: 'token-abc', action: 'clock-in', projectId: 'p1' }),
        headers: { 'Content-Type': 'application/json' },
      })
    )

    expect(res.status).toBe(200)
    expect(prisma.timeLog.create).toHaveBeenCalledWith(
      expect.objectContaining({
        data: expect.objectContaining({ userId: 'u1', projectId: 'p1' }),
      })
    )
  })

  it('retourne 400 si déjà pointé', async () => {
    ;(prisma.user.findUnique as jest.Mock).mockResolvedValue(worker)
    ;(prisma.timeLog.findFirst as jest.Mock).mockResolvedValue({
      id: 'tl1',
      clockOut: null,
    })

    const res = await POST(
      new Request('http://localhost/api/clock', {
        method: 'POST',
        body: JSON.stringify({ token: 'token-abc', action: 'clock-in', projectId: 'p1' }),
        headers: { 'Content-Type': 'application/json' },
      })
    )

    expect(res.status).toBe(400)
  })
})

describe('POST /api/clock — clock-out', () => {
  it('met à jour clockOut du log actif', async () => {
    ;(prisma.user.findUnique as jest.Mock).mockResolvedValue(worker)
    ;(prisma.timeLog.findFirst as jest.Mock).mockResolvedValue({
      id: 'tl1',
      clockIn: new Date(),
      clockOut: null,
    })
    ;(prisma.timeLog.update as jest.Mock).mockResolvedValue({
      id: 'tl1',
      clockOut: new Date(),
    })

    const res = await POST(
      new Request('http://localhost/api/clock', {
        method: 'POST',
        body: JSON.stringify({ token: 'token-abc', action: 'clock-out' }),
        headers: { 'Content-Type': 'application/json' },
      })
    )

    expect(res.status).toBe(200)
    expect(prisma.timeLog.update).toHaveBeenCalled()
  })

  it('retourne 400 si pas de log actif', async () => {
    ;(prisma.user.findUnique as jest.Mock).mockResolvedValue(worker)
    ;(prisma.timeLog.findFirst as jest.Mock).mockResolvedValue(null)

    const res = await POST(
      new Request('http://localhost/api/clock', {
        method: 'POST',
        body: JSON.stringify({ token: 'token-abc', action: 'clock-out' }),
        headers: { 'Content-Type': 'application/json' },
      })
    )

    expect(res.status).toBe(400)
  })
})
```

- [ ] **Étape 2 : Lancer les tests → doivent échouer**

```bash
npx jest __tests__/api/clock.test.ts
```

Expected : `Cannot find module '@/app/api/clock/route'`

- [ ] **Étape 3 : Créer `app/api/clock/route.ts`**

```ts
import { NextResponse } from 'next/server'
import { prisma } from '@/lib/prisma'

async function resolveWorker(token: string | null) {
  if (!token) return null
  return prisma.user.findUnique({
    where: { workerToken: token, role: 'OUVRIER' },
  })
}

function todayRange() {
  const start = new Date()
  start.setHours(0, 0, 0, 0)
  const end = new Date()
  end.setHours(23, 59, 59, 999)
  return { gte: start, lte: end }
}

export async function GET(req: Request) {
  const token = new URL(req.url).searchParams.get('token')
  const worker = await resolveWorker(token)
  if (!worker) {
    return NextResponse.json({ error: 'Token invalide' }, { status: 401 })
  }

  const activeLog = await prisma.timeLog.findFirst({
    where: { userId: worker.id, date: todayRange(), clockOut: null },
  })

  return NextResponse.json({
    status: activeLog ? 'clocked-in' : 'idle',
    worker: { id: worker.id, name: worker.name },
    activeLog,
  })
}

export async function POST(req: Request) {
  const { token, action, projectId } = await req.json()
  const worker = await resolveWorker(token)
  if (!worker) {
    return NextResponse.json({ error: 'Token invalide' }, { status: 401 })
  }

  const activeLog = await prisma.timeLog.findFirst({
    where: { userId: worker.id, date: todayRange(), clockOut: null },
  })

  if (action === 'clock-in') {
    if (activeLog) {
      return NextResponse.json({ error: 'Déjà pointé' }, { status: 400 })
    }
    if (!projectId) {
      return NextResponse.json({ error: 'projectId requis' }, { status: 400 })
    }
    const now = new Date()
    const timeLog = await prisma.timeLog.create({
      data: {
        userId: worker.id,
        projectId,
        clockIn: now,
        date: now,
      },
    })
    return NextResponse.json({ timeLog })
  }

  if (action === 'clock-out') {
    if (!activeLog) {
      return NextResponse.json({ error: 'Pas de pointage actif' }, { status: 400 })
    }
    const timeLog = await prisma.timeLog.update({
      where: { id: activeLog.id },
      data: { clockOut: new Date() },
    })
    return NextResponse.json({ timeLog })
  }

  return NextResponse.json({ error: 'Action invalide' }, { status: 400 })
}
```

- [ ] **Étape 4 : Lancer les tests → doivent passer**

```bash
npx jest __tests__/api/clock.test.ts
```

Expected : `7 passed`

- [ ] **Étape 5 : Commit**

```bash
git add app/api/clock/ __tests__/api/clock.test.ts
git commit -m "feat: API clock GET/POST state machine + tests"
```

---

### Task 9: API /reports/[period]

**Files:**
- Create: `app/api/reports/[period]/route.ts`

- [ ] **Étape 1 : Créer `app/api/reports/[period]/route.ts`**

```ts
import { NextResponse } from 'next/server'
import { prisma } from '@/lib/prisma'
import { requirePatron } from '@/lib/rbac'
import { groupLogsByProject, groupLogsByUser } from '@/lib/reports'

function getPeriodRange(period: string) {
  const now = new Date()
  if (period === 'week') {
    const start = new Date(now)
    start.setDate(now.getDate() - now.getDay() + 1)
    start.setHours(0, 0, 0, 0)
    const end = new Date(start)
    end.setDate(start.getDate() + 6)
    end.setHours(23, 59, 59, 999)
    return { gte: start, lte: end }
  }
  const start = new Date(now.getFullYear(), now.getMonth(), 1)
  const end = new Date(now.getFullYear(), now.getMonth() + 1, 0, 23, 59, 59, 999)
  return { gte: start, lte: end }
}

export async function GET(
  _req: Request,
  { params }: { params: Promise<{ period: string }> }
) {
  const { error, session } = await requirePatron()
  if (error) return error

  const { period } = await params
  if (period !== 'week' && period !== 'month') {
    return NextResponse.json({ error: 'Période invalide (week | month)' }, { status: 400 })
  }

  const companyId = (session!.user as any).companyId
  const range = getPeriodRange(period)

  const logs = await prisma.timeLog.findMany({
    where: { user: { companyId }, date: range },
    include: {
      user: { select: { id: true, name: true } },
      project: { select: { id: true, name: true } },
    },
    orderBy: { clockIn: 'asc' },
  })

  const byProject = groupLogsByProject(logs)
  const byUser = groupLogsByUser(logs)

  return NextResponse.json({ logs, byProject, byUser, period, range })
}
```

- [ ] **Étape 2 : Tester en dev**

```bash
curl http://localhost:3000/api/reports/week -H "Cookie: COOKIE"
```

Expected : `{"logs":[...],"byProject":{...},"byUser":{...},"period":"week",...}`

- [ ] **Étape 3 : Commit**

```bash
git add app/api/reports/
git commit -m "feat: API reports GET week/month"
```

---

### Task 10: UI Dashboard (layout + pages)

**Files:**
- Create: `app/dashboard/layout.tsx`
- Create: `app/dashboard/page.tsx`
- Create: `app/dashboard/projects/page.tsx`
- Create: `app/dashboard/team/page.tsx`
- Create: `app/dashboard/reports/page.tsx`

- [ ] **Étape 1 : Créer `app/dashboard/layout.tsx`**

```tsx
import { auth } from '@/lib/auth'
import { redirect } from 'next/navigation'
import Link from 'next/link'

export default async function DashboardLayout({
  children,
}: {
  children: React.ReactNode
}) {
  const session = await auth()
  if (!session) redirect('/login')

  return (
    <div className="min-h-screen bg-gray-50 flex">
      <aside className="w-56 bg-white border-r flex flex-col p-4 gap-1">
        <div className="text-lg font-bold text-orange-500 mb-6">BTP Pointage</div>
        <NavLink href="/dashboard">Tableau de bord</NavLink>
        <NavLink href="/dashboard/projects">Chantiers</NavLink>
        <NavLink href="/dashboard/team">Ouvriers</NavLink>
        <NavLink href="/dashboard/reports">Rapports</NavLink>
        <div className="mt-auto">
          <form action="/api/auth/signout" method="POST">
            <button
              type="submit"
              className="w-full text-left text-sm text-gray-500 hover:text-gray-800 py-2"
            >
              Déconnexion
            </button>
          </form>
        </div>
      </aside>
      <main className="flex-1 p-8">{children}</main>
    </div>
  )
}

function NavLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link
      href={href}
      className="text-sm text-gray-700 hover:bg-orange-50 hover:text-orange-600 rounded-lg px-3 py-2"
    >
      {children}
    </Link>
  )
}
```

- [ ] **Étape 2 : Créer `app/dashboard/page.tsx`**

```tsx
import { auth } from '@/lib/auth'
import { prisma } from '@/lib/prisma'

export default async function DashboardPage() {
  const session = await auth()
  const companyId = (session!.user as any).companyId

  const [projectCount, workerCount] = await Promise.all([
    prisma.project.count({ where: { companyId, status: 'EN_COURS' } }),
    prisma.user.count({ where: { companyId, role: 'OUVRIER' } }),
  ])

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-900">Tableau de bord</h1>
      <div className="grid grid-cols-2 gap-4 max-w-lg">
        <StatCard label="Chantiers en cours" value={projectCount} />
        <StatCard label="Ouvriers" value={workerCount} />
      </div>
    </div>
  )
}

function StatCard({ label, value }: { label: string; value: number }) {
  return (
    <div className="bg-white rounded-xl border p-6">
      <p className="text-sm text-gray-500">{label}</p>
      <p className="text-3xl font-bold text-gray-900 mt-1">{value}</p>
    </div>
  )
}
```

- [ ] **Étape 3 : Créer `app/dashboard/projects/page.tsx`**

```tsx
'use client'
import { useEffect, useState } from 'react'

type Project = {
  id: string
  name: string
  address: string | null
  status: string
  createdAt: string
}

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [name, setName] = useState('')
  const [address, setAddress] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    fetch('/api/projects')
      .then((r) => r.json())
      .then(setProjects)
  }, [])

  async function createProject(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    const res = await fetch('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, address }),
    })
    const data = await res.json()
    if (!res.ok) {
      setError(data.error)
    } else {
      setProjects((prev) => [data, ...prev])
      setName('')
      setAddress('')
    }
  }

  return (
    <div className="space-y-6 max-w-2xl">
      <h1 className="text-2xl font-bold text-gray-900">Chantiers</h1>

      <form onSubmit={createProject} className="bg-white rounded-xl border p-6 space-y-3">
        <h2 className="font-semibold text-gray-800">Nouveau chantier</h2>
        {error && <p className="text-red-600 text-sm">{error}</p>}
        <input
          placeholder="Nom du chantier"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="w-full border rounded-lg px-3 py-2 text-sm"
          required
        />
        <input
          placeholder="Adresse (optionnel)"
          value={address}
          onChange={(e) => setAddress(e.target.value)}
          className="w-full border rounded-lg px-3 py-2 text-sm"
        />
        <button
          type="submit"
          className="bg-orange-500 text-white rounded-lg px-4 py-2 text-sm font-medium hover:bg-orange-600"
        >
          Créer
        </button>
      </form>

      <div className="space-y-2">
        {projects.map((p) => (
          <div key={p.id} className="bg-white rounded-xl border p-4 flex justify-between items-center">
            <div>
              <p className="font-medium text-gray-900">{p.name}</p>
              {p.address && <p className="text-sm text-gray-500">{p.address}</p>}
            </div>
            <span
              className={`text-xs px-2 py-1 rounded-full font-medium ${
                p.status === 'EN_COURS'
                  ? 'bg-green-100 text-green-700'
                  : 'bg-gray-100 text-gray-600'
              }`}
            >
              {p.status === 'EN_COURS' ? 'En cours' : 'Terminé'}
            </span>
          </div>
        ))}
        {projects.length === 0 && (
          <p className="text-gray-400 text-sm">Aucun chantier pour l'instant.</p>
        )}
      </div>
    </div>
  )
}
```

- [ ] **Étape 4 : Créer `app/dashboard/team/page.tsx`**

```tsx
'use client'
import { useEffect, useState } from 'react'

type Worker = {
  id: string
  name: string
  workerToken: string
}

export default function TeamPage() {
  const [workers, setWorkers] = useState<Worker[]>([])
  const [name, setName] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    fetch('/api/team')
      .then((r) => r.json())
      .then(setWorkers)
  }, [])

  async function createWorker(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    const res = await fetch('/api/team', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    })
    const data = await res.json()
    if (!res.ok) {
      setError(data.error)
    } else {
      setWorkers((prev) => [...prev, data])
      setName('')
    }
  }

  async function deleteWorker(id: string) {
    if (!confirm('Supprimer cet ouvrier ?')) return
    await fetch(`/api/team?id=${id}`, { method: 'DELETE' })
    setWorkers((prev) => prev.filter((w) => w.id !== id))
  }

  const clockLink = (token: string) =>
    `${window.location.origin}/clock?token=${token}`

  return (
    <div className="space-y-6 max-w-2xl">
      <h1 className="text-2xl font-bold text-gray-900">Ouvriers</h1>

      <form onSubmit={createWorker} className="bg-white rounded-xl border p-6 space-y-3">
        <h2 className="font-semibold text-gray-800">Ajouter un ouvrier</h2>
        {error && <p className="text-red-600 text-sm">{error}</p>}
        <input
          placeholder="Prénom Nom"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="w-full border rounded-lg px-3 py-2 text-sm"
          required
        />
        <button
          type="submit"
          className="bg-orange-500 text-white rounded-lg px-4 py-2 text-sm font-medium hover:bg-orange-600"
        >
          Ajouter
        </button>
      </form>

      <div className="space-y-2">
        {workers.map((w) => (
          <div key={w.id} className="bg-white rounded-xl border p-4 space-y-2">
            <div className="flex justify-between items-center">
              <p className="font-medium text-gray-900">{w.name}</p>
              <button
                onClick={() => deleteWorker(w.id)}
                className="text-xs text-red-500 hover:underline"
              >
                Supprimer
              </button>
            </div>
            <div className="flex items-center gap-2">
              <input
                readOnly
                value={clockLink(w.workerToken)}
                className="flex-1 border rounded-lg px-3 py-1 text-xs text-gray-500 bg-gray-50"
              />
              <button
                onClick={() => navigator.clipboard.writeText(clockLink(w.workerToken))}
                className="text-xs text-orange-500 hover:underline"
              >
                Copier
              </button>
            </div>
          </div>
        ))}
        {workers.length === 0 && (
          <p className="text-gray-400 text-sm">Aucun ouvrier pour l'instant.</p>
        )}
      </div>
    </div>
  )
}
```

- [ ] **Étape 5 : Vérifier le dashboard en dev**

```bash
npm run dev
```

- Aller sur http://localhost:3000/dashboard → stats
- http://localhost:3000/dashboard/projects → créer un chantier
- http://localhost:3000/dashboard/team → créer un ouvrier, copier son lien

- [ ] **Étape 6 : Commit**

```bash
git add app/dashboard/
git commit -m "feat: dashboard layout + projects + team pages"
```

---

### Task 11: Page pointage ouvrier (PWA)

**Files:**
- Create: `app/clock/page.tsx`

- [ ] **Étape 1 : Créer `app/clock/page.tsx`**

```tsx
'use client'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import { Suspense } from 'react'

type ClockState = {
  status: 'idle' | 'clocked-in' | 'error'
  worker?: { name: string }
  activeLog?: { clockIn: string; projectId: string }
}

type Project = {
  id: string
  name: string
}

function ClockContent() {
  const params = useSearchParams()
  const token = params.get('token') ?? ''

  const [state, setState] = useState<ClockState>({ status: 'idle' })
  const [projects, setProjects] = useState<Project[]>([])
  const [selectedProject, setSelectedProject] = useState('')
  const [loading, setLoading] = useState(true)
  const [message, setMessage] = useState('')

  useEffect(() => {
    if (!token) {
      setState({ status: 'error' })
      setLoading(false)
      return
    }

    Promise.all([
      fetch(`/api/clock?token=${token}`).then((r) => r.json()),
      fetch(`/api/clock/projects?token=${token}`).then((r) => r.json()),
    ]).then(([clockData, projectsData]) => {
      setState(clockData)
      setProjects(Array.isArray(projectsData) ? projectsData : [])
      setLoading(false)
    })
  }, [token])

  async function handleAction(action: 'clock-in' | 'clock-out') {
    setMessage('')
    const body: Record<string, string> = { token, action }
    if (action === 'clock-in') body.projectId = selectedProject

    const res = await fetch('/api/clock', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    const data = await res.json()

    if (res.ok) {
      setState((prev) => ({
        ...prev,
        status: action === 'clock-in' ? 'clocked-in' : 'idle',
        activeLog: action === 'clock-in' ? data.timeLog : undefined,
      }))
      setMessage(action === 'clock-in' ? 'Pointage enregistré !' : 'Départ enregistré !')
    } else {
      setMessage(data.error ?? 'Erreur')
    }
  }

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <p className="text-gray-500">Chargement...</p>
      </div>
    )
  }

  if (state.status === 'error' || !state.worker) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <p className="text-red-500">Lien invalide ou expiré.</p>
      </div>
    )
  }

  const now = new Date().toLocaleTimeString('fr-FR', {
    hour: '2-digit',
    minute: '2-digit',
  })

  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-lg w-full max-w-sm p-8 space-y-6 text-center">
        <div>
          <p className="text-gray-500 text-sm">Bonjour,</p>
          <h1 className="text-2xl font-bold text-gray-900">{state.worker.name}</h1>
          <p className="text-4xl font-mono font-bold text-orange-500 mt-2">{now}</p>
        </div>

        {message && (
          <p className="text-sm font-medium text-green-600 bg-green-50 rounded-lg py-2 px-3">
            {message}
          </p>
        )}

        {state.status === 'idle' ? (
          <div className="space-y-3">
            <select
              value={selectedProject}
              onChange={(e) => setSelectedProject(e.target.value)}
              className="w-full border rounded-lg px-3 py-2 text-sm"
              required
            >
              <option value="">Sélectionner un chantier</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <button
              onClick={() => handleAction('clock-in')}
              disabled={!selectedProject}
              className="w-full bg-green-500 text-white rounded-xl py-4 text-lg font-bold hover:bg-green-600 disabled:opacity-50"
            >
              Pointer l'arrivée
            </button>
          </div>
        ) : (
          <div className="space-y-3">
            <p className="text-sm text-gray-500">
              En cours depuis{' '}
              {state.activeLog
                ? new Date(state.activeLog.clockIn).toLocaleTimeString('fr-FR', {
                    hour: '2-digit',
                    minute: '2-digit',
                  })
                : '—'}
            </p>
            <button
              onClick={() => handleAction('clock-out')}
              className="w-full bg-red-500 text-white rounded-xl py-4 text-lg font-bold hover:bg-red-600"
            >
              Pointer le départ
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

export default function ClockPage() {
  return (
    <Suspense>
      <ClockContent />
    </Suspense>
  )
}
```

- [ ] **Étape 2 : Ajouter `app/api/clock/projects/route.ts`** (projets disponibles pour l'ouvrier)

```ts
import { NextResponse } from 'next/server'
import { prisma } from '@/lib/prisma'

export async function GET(req: Request) {
  const token = new URL(req.url).searchParams.get('token')
  if (!token) {
    return NextResponse.json({ error: 'Token requis' }, { status: 400 })
  }

  const worker = await prisma.user.findUnique({
    where: { workerToken: token, role: 'OUVRIER' },
  })
  if (!worker) {
    return NextResponse.json({ error: 'Token invalide' }, { status: 401 })
  }

  const projects = await prisma.project.findMany({
    where: { companyId: worker.companyId, status: 'EN_COURS' },
    select: { id: true, name: true },
    orderBy: { name: 'asc' },
  })

  return NextResponse.json(projects)
}
```

- [ ] **Étape 3 : Tester le flux complet**

```bash
npm run dev
```

1. Aller sur /dashboard/team → créer un ouvrier → copier son lien
2. Ouvrir le lien dans un nouvel onglet (ou téléphone en local)
3. Sélectionner un chantier → cliquer "Pointer l'arrivée" → message de confirmation
4. Cliquer "Pointer le départ"
5. Vérifier dans Prisma Studio que le TimeLog est créé avec clockIn ET clockOut

- [ ] **Étape 4 : Commit**

```bash
git add app/clock/ app/api/clock/projects/
git commit -m "feat: page pointage ouvrier PWA"
```

---

### Task 12: Page rapports + export PDF

**Files:**
- Create: `components/ReportPDF.tsx`
- Create: `app/dashboard/reports/page.tsx`

- [ ] **Étape 1 : Créer `components/ReportPDF.tsx`**

```tsx
import { Document, Page, Text, View, StyleSheet } from '@react-pdf/renderer'

const styles = StyleSheet.create({
  page: { padding: 40, fontFamily: 'Helvetica' },
  title: { fontSize: 18, fontWeight: 'bold', marginBottom: 20 },
  section: { marginBottom: 16 },
  sectionTitle: { fontSize: 12, fontWeight: 'bold', marginBottom: 8, color: '#ea580c' },
  row: { flexDirection: 'row', borderBottomWidth: 1, borderBottomColor: '#e5e7eb', paddingVertical: 6 },
  cell: { flex: 1, fontSize: 10, color: '#374151' },
  header: { flex: 1, fontSize: 10, fontWeight: 'bold', color: '#111827' },
  total: { fontSize: 11, fontWeight: 'bold', marginTop: 8 },
})

type ReportData = {
  period: string
  byUser: Record<string, { totalHours: number; logs: any[] }>
  byProject: Record<string, { totalHours: number; logs: any[] }>
  userNames: Record<string, string>
  projectNames: Record<string, string>
}

export function ReportPDF({ data }: { data: ReportData }) {
  const totalHours = Object.values(data.byUser).reduce(
    (sum, u) => sum + u.totalHours,
    0
  )

  return (
    <Document>
      <Page size="A4" style={styles.page}>
        <Text style={styles.title}>
          Rapport heures — {data.period === 'week' ? 'Semaine en cours' : 'Mois en cours'}
        </Text>

        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Par ouvrier</Text>
          <View style={styles.row}>
            <Text style={styles.header}>Ouvrier</Text>
            <Text style={styles.header}>Heures totales</Text>
          </View>
          {Object.entries(data.byUser).map(([userId, { totalHours }]) => (
            <View key={userId} style={styles.row}>
              <Text style={styles.cell}>{data.userNames[userId] ?? userId}</Text>
              <Text style={styles.cell}>{totalHours.toFixed(1)} h</Text>
            </View>
          ))}
          <Text style={styles.total}>Total : {totalHours.toFixed(1)} h</Text>
        </View>

        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Par chantier</Text>
          <View style={styles.row}>
            <Text style={styles.header}>Chantier</Text>
            <Text style={styles.header}>Heures totales</Text>
          </View>
          {Object.entries(data.byProject).map(([projectId, { totalHours }]) => (
            <View key={projectId} style={styles.row}>
              <Text style={styles.cell}>{data.projectNames[projectId] ?? projectId}</Text>
              <Text style={styles.cell}>{totalHours.toFixed(1)} h</Text>
            </View>
          ))}
        </View>
      </Page>
    </Document>
  )
}
```

- [ ] **Étape 2 : Créer `app/dashboard/reports/page.tsx`**

```tsx
'use client'
import { useEffect, useState } from 'react'
import dynamic from 'next/dynamic'

const PDFDownloadLink = dynamic(
  () => import('@react-pdf/renderer').then((m) => m.PDFDownloadLink),
  { ssr: false }
)

import { ReportPDF } from '@/components/ReportPDF'

type ReportResponse = {
  period: string
  byProject: Record<string, { totalHours: number; logs: any[] }>
  byUser: Record<string, { totalHours: number; logs: any[] }>
  logs: Array<{
    user: { id: string; name: string }
    project: { id: string; name: string }
    clockIn: string
    clockOut: string | null
  }>
}

export default function ReportsPage() {
  const [period, setPeriod] = useState<'week' | 'month'>('week')
  const [data, setData] = useState<ReportResponse | null>(null)

  useEffect(() => {
    fetch(`/api/reports/${period}`)
      .then((r) => r.json())
      .then(setData)
  }, [period])

  const userNames: Record<string, string> = {}
  const projectNames: Record<string, string> = {}
  data?.logs.forEach((log) => {
    userNames[log.user.id] = log.user.name
    projectNames[log.project.id] = log.project.name
  })

  return (
    <div className="space-y-6 max-w-2xl">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-gray-900">Rapports</h1>
        <div className="flex gap-2">
          <button
            onClick={() => setPeriod('week')}
            className={`px-4 py-2 rounded-lg text-sm font-medium ${
              period === 'week'
                ? 'bg-orange-500 text-white'
                : 'bg-white border text-gray-700'
            }`}
          >
            Semaine
          </button>
          <button
            onClick={() => setPeriod('month')}
            className={`px-4 py-2 rounded-lg text-sm font-medium ${
              period === 'month'
                ? 'bg-orange-500 text-white'
                : 'bg-white border text-gray-700'
            }`}
          >
            Mois
          </button>
        </div>
      </div>

      {data && (
        <>
          <div className="grid grid-cols-2 gap-4">
            <div className="bg-white rounded-xl border p-4">
              <p className="text-sm text-gray-500">Ouvriers actifs</p>
              <p className="text-2xl font-bold text-gray-900 mt-1">
                {Object.keys(data.byUser).length}
              </p>
            </div>
            <div className="bg-white rounded-xl border p-4">
              <p className="text-sm text-gray-500">Heures totales</p>
              <p className="text-2xl font-bold text-gray-900 mt-1">
                {Object.values(data.byUser)
                  .reduce((s, u) => s + u.totalHours, 0)
                  .toFixed(1)}{' '}
                h
              </p>
            </div>
          </div>

          <div className="bg-white rounded-xl border overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-gray-50">
                <tr>
                  <th className="text-left px-4 py-3 font-semibold text-gray-700">Ouvrier</th>
                  <th className="text-right px-4 py-3 font-semibold text-gray-700">Heures</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(data.byUser).map(([userId, { totalHours }]) => (
                  <tr key={userId} className="border-t">
                    <td className="px-4 py-3 text-gray-900">{userNames[userId]}</td>
                    <td className="px-4 py-3 text-right text-gray-700">
                      {totalHours.toFixed(1)} h
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <PDFDownloadLink
            document={
              <ReportPDF
                data={{ period, byUser: data.byUser, byProject: data.byProject, userNames, projectNames }}
              />
            }
            fileName={`rapport-${period}-${new Date().toISOString().slice(0, 10)}.pdf`}
            className="inline-block bg-orange-500 text-white rounded-lg px-4 py-2 text-sm font-medium hover:bg-orange-600"
          >
            {({ loading }) => (loading ? 'Génération...' : 'Télécharger PDF')}
          </PDFDownloadLink>
        </>
      )}

      {!data && <p className="text-gray-400 text-sm">Chargement...</p>}
    </div>
  )
}
```

- [ ] **Étape 3 : Vérifier le rapport**

```bash
npm run dev
```

- Pointer quelques heures via /clock (avec un ouvrier test)
- Aller sur /dashboard/reports → les heures doivent apparaître
- Cliquer "Télécharger PDF" → le PDF doit s'ouvrir avec les données

- [ ] **Étape 4 : Commit**

```bash
git add components/ReportPDF.tsx app/dashboard/reports/
git commit -m "feat: rapports heures + export PDF"
```

---

### Task 13: Landing page

**Files:**
- Modify: `app/page.tsx`
- Modify: `app/layout.tsx`

- [ ] **Étape 1 : Modifier `app/layout.tsx`**

```tsx
import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'BTP Pointage — Gestion du temps pour artisans',
  description: 'Suivez les heures de vos ouvriers par chantier, générez des rapports PDF en un clic.',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr">
      <body className="antialiased">{children}</body>
    </html>
  )
}
```

- [ ] **Étape 2 : Créer `app/page.tsx`**

```tsx
import Link from 'next/link'

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-white">
      <header className="max-w-5xl mx-auto px-6 py-4 flex justify-between items-center">
        <span className="text-xl font-bold text-orange-500">BTP Pointage</span>
        <div className="flex gap-3">
          <Link
            href="/login"
            className="text-sm text-gray-600 hover:text-gray-900 px-4 py-2"
          >
            Connexion
          </Link>
          <Link
            href="/register"
            className="text-sm bg-orange-500 text-white rounded-lg px-4 py-2 hover:bg-orange-600"
          >
            Essayer gratuitement
          </Link>
        </div>
      </header>

      <main className="max-w-3xl mx-auto px-6 py-24 text-center space-y-6">
        <h1 className="text-5xl font-extrabold text-gray-900 leading-tight">
          Le pointage chantier,{' '}
          <span className="text-orange-500">enfin simple</span>
        </h1>
        <p className="text-xl text-gray-500 max-w-xl mx-auto">
          Vos ouvriers pointent depuis leur téléphone. Vous suivez les heures par chantier
          et exportez les rapports en un clic.
        </p>
        <Link
          href="/register"
          className="inline-block bg-orange-500 text-white text-lg font-semibold rounded-xl px-8 py-4 hover:bg-orange-600"
        >
          Démarrer gratuitement
        </Link>
        <p className="text-sm text-gray-400">Gratuit · Sans carte bancaire · 2 minutes</p>
      </main>

      <section className="max-w-4xl mx-auto px-6 py-16">
        <div className="grid grid-cols-3 gap-8 text-center">
          <Feature
            title="Pointage mobile"
            desc="Vos ouvriers pointent depuis leur téléphone via un lien unique. Aucune app à installer."
          />
          <Feature
            title="Suivi par chantier"
            desc="Visualisez les heures par chantier et par ouvrier en temps réel."
          />
          <Feature
            title="Export PDF"
            desc="Générez un rapport PDF chaque semaine ou chaque mois pour la paye."
          />
        </div>
      </section>

      <section className="max-w-2xl mx-auto px-6 py-16 text-center space-y-8">
        <h2 className="text-3xl font-bold text-gray-900">Tarifs simples</h2>
        <div className="grid grid-cols-2 gap-6">
          <PricingCard
            plan="Gratuit"
            price="0 €"
            features={['1 chantier', '3 ouvriers', 'Export PDF']}
          />
          <PricingCard
            plan="Pro"
            price="39 €/mois"
            features={['Chantiers illimités', 'Ouvriers illimités', 'Export PDF', 'Support prioritaire']}
            highlighted
          />
        </div>
      </section>
    </div>
  )
}

function Feature({ title, desc }: { title: string; desc: string }) {
  return (
    <div className="space-y-2">
      <h3 className="font-semibold text-gray-900">{title}</h3>
      <p className="text-sm text-gray-500">{desc}</p>
    </div>
  )
}

function PricingCard({
  plan,
  price,
  features,
  highlighted,
}: {
  plan: string
  price: string
  features: string[]
  highlighted?: boolean
}) {
  return (
    <div
      className={`rounded-2xl border p-6 text-left space-y-4 ${
        highlighted ? 'border-orange-500 ring-2 ring-orange-200' : ''
      }`}
    >
      <div>
        <p className="text-sm font-medium text-gray-500">{plan}</p>
        <p className="text-3xl font-extrabold text-gray-900">{price}</p>
      </div>
      <ul className="space-y-2">
        {features.map((f) => (
          <li key={f} className="text-sm text-gray-700 flex gap-2">
            <span className="text-orange-500">✓</span> {f}
          </li>
        ))}
      </ul>
      <Link
        href="/register"
        className={`block text-center rounded-lg py-2 text-sm font-medium ${
          highlighted
            ? 'bg-orange-500 text-white hover:bg-orange-600'
            : 'border text-gray-700 hover:bg-gray-50'
        }`}
      >
        Commencer
      </Link>
    </div>
  )
}
```

- [ ] **Étape 3 : Vérifier la landing page**

```bash
npm run dev
```

Ouvrir http://localhost:3000 — vérifier le rendu hero + features + pricing.

- [ ] **Étape 4 : Commit**

```bash
git add app/page.tsx app/layout.tsx
git commit -m "feat: landing page + pricing"
```

---

### Task 14: Stripe (checkout + webhook + enforcement)

**Files:**
- Create: `app/api/stripe/checkout/route.ts`
- Create: `app/api/stripe/webhook/route.ts`

- [ ] **Étape 1 : Créer un produit Stripe**

Dans https://dashboard.stripe.com :
1. Créer un produit "BTP Pointage Pro"
2. Ajouter un prix récurrent : 39 €/mois
3. Copier le `price_id` dans `.env.local` → `STRIPE_PRO_PRICE_ID=price_xxx`

- [ ] **Étape 2 : Créer `app/api/stripe/checkout/route.ts`**

```ts
import { NextResponse } from 'next/server'
import Stripe from 'stripe'
import { requirePatron } from '@/lib/rbac'
import { prisma } from '@/lib/prisma'

const stripe = new Stripe(process.env.STRIPE_SECRET_KEY!)

export async function POST() {
  const { error, session } = await requirePatron()
  if (error) return error

  const companyId = (session!.user as any).companyId
  const company = await prisma.company.findUnique({ where: { id: companyId } })

  const checkout = await stripe.checkout.sessions.create({
    mode: 'subscription',
    line_items: [{ price: process.env.STRIPE_PRO_PRICE_ID!, quantity: 1 }],
    success_url: `${process.env.NEXTAUTH_URL}/dashboard?upgrade=success`,
    cancel_url: `${process.env.NEXTAUTH_URL}/dashboard`,
    metadata: { companyId },
    customer_email: session!.user?.email ?? undefined,
  })

  return NextResponse.json({ url: checkout.url })
}
```

- [ ] **Étape 3 : Créer `app/api/stripe/webhook/route.ts`**

```ts
import { NextResponse } from 'next/server'
import Stripe from 'stripe'
import { prisma } from '@/lib/prisma'

const stripe = new Stripe(process.env.STRIPE_SECRET_KEY!)

export async function POST(req: Request) {
  const body = await req.text()
  const sig = req.headers.get('stripe-signature')!

  let event: Stripe.Event
  try {
    event = stripe.webhooks.constructEvent(body, sig, process.env.STRIPE_WEBHOOK_SECRET!)
  } catch {
    return NextResponse.json({ error: 'Webhook invalide' }, { status: 400 })
  }

  if (event.type === 'checkout.session.completed') {
    const session = event.data.object as Stripe.Checkout.Session
    const companyId = session.metadata?.companyId
    if (companyId) {
      await prisma.company.update({
        where: { id: companyId },
        data: { plan: 'PRO' },
      })
    }
  }

  if (
    event.type === 'customer.subscription.deleted' ||
    event.type === 'invoice.payment_failed'
  ) {
    const obj = event.data.object as any
    const companyId = obj.metadata?.companyId
    if (companyId) {
      await prisma.company.update({
        where: { id: companyId },
        data: { plan: 'FREE' },
      })
    }
  }

  return NextResponse.json({ ok: true })
}
```

- [ ] **Étape 4 : Ajouter un bouton "Passer en Pro" dans le dashboard**

Dans `app/dashboard/page.tsx`, ajouter sous les stats :

```tsx
{/* Ajouter après les StatCards */}
<UpgradeButton />
```

Et en bas du fichier :

```tsx
'use client'
function UpgradeButton() {
  async function handleUpgrade() {
    const res = await fetch('/api/stripe/checkout', { method: 'POST' })
    const { url } = await res.json()
    if (url) window.location.href = url
  }

  return (
    <button
      onClick={handleUpgrade}
      className="bg-orange-500 text-white rounded-lg px-4 py-2 text-sm font-medium hover:bg-orange-600"
    >
      Passer en Pro — 39 €/mois
    </button>
  )
}
```

Note : `app/dashboard/page.tsx` est un Server Component. Extraire `UpgradeButton` dans `components/UpgradeButton.tsx` avec `'use client'` en tête.

- [ ] **Étape 5 : Tester le webhook en local avec Stripe CLI**

```bash
# Installer Stripe CLI si besoin : https://stripe.com/docs/stripe-cli
stripe listen --forward-to localhost:3000/api/stripe/webhook
```

Puis tester un checkout en cliquant "Passer en Pro" dans le dashboard.

- [ ] **Étape 6 : Commit**

```bash
git add app/api/stripe/ components/UpgradeButton.tsx
git commit -m "feat: Stripe checkout + webhook + upgrade plan PRO"
```

---

### Task 15: PWA manifest

**Files:**
- Create: `app/manifest.ts`
- Create: `public/icon-192.png` (à fournir)
- Create: `public/icon-512.png` (à fournir)

- [ ] **Étape 1 : Créer `app/manifest.ts`**

```ts
import type { MetadataRoute } from 'next'

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: 'BTP Pointage',
    short_name: 'BTP Pointage',
    description: 'Pointage chantier pour ouvriers',
    start_url: '/clock',
    display: 'standalone',
    background_color: '#ffffff',
    theme_color: '#ea580c',
    icons: [
      { src: '/icon-192.png', sizes: '192x192', type: 'image/png' },
      { src: '/icon-512.png', sizes: '512x512', type: 'image/png' },
    ],
  }
}
```

- [ ] **Étape 2 : Générer les icônes**

Créer deux icônes PNG (orange sur fond blanc) :
- `public/icon-192.png` — 192×192 px
- `public/icon-512.png` — 512×512 px

Outil rapide : https://favicon.io (générer depuis texte "BTP")

- [ ] **Étape 3 : Ajouter le lien manifest dans `app/layout.tsx`**

```tsx
export const metadata: Metadata = {
  title: 'BTP Pointage — Gestion du temps pour artisans',
  description: 'Suivez les heures de vos ouvriers par chantier, générez des rapports PDF en un clic.',
  manifest: '/manifest.webmanifest',
}
```

- [ ] **Étape 4 : Vérifier l'installation PWA**

```bash
npm run dev
```

Sur mobile (ou Chrome DevTools → onglet Application → Manifest) : vérifier que le manifest est détecté et que le bouton "Ajouter à l'écran d'accueil" apparaît sur la page /clock.

- [ ] **Étape 5 : Commit final**

```bash
git add app/manifest.ts public/
git commit -m "feat: PWA manifest page pointage ouvrier"
```

---

## Tous les tests

Lancer la suite complète :

```bash
npx jest
```

Expected :
```
PASS __tests__/lib/reports.test.ts (3 tests)
PASS __tests__/api/clock.test.ts (7 tests)
PASS __tests__/api/projects.test.ts (4 tests)
```

---

## Déploiement (Vercel)

```bash
npm install -g vercel
vercel
```

Variables d'environnement à configurer dans le dashboard Vercel :
- `DATABASE_URL`
- `NEXTAUTH_SECRET`
- `NEXTAUTH_URL` (URL Vercel)
- `STRIPE_SECRET_KEY`
- `STRIPE_WEBHOOK_SECRET`
- `STRIPE_PRO_PRICE_ID`

Après déploiement : mettre à jour l'URL du webhook Stripe avec l'URL Vercel.
