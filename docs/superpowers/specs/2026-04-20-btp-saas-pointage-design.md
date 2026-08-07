# Design Spec — SaaS Pointage BTP pour artisans

**Date :** 2026-04-20  
**Statut :** Approuvé  

---

## Vision

Un SaaS de gestion du temps pour artisans et PME BTP françaises. Le patron gère ses chantiers et ses ouvriers depuis un dashboard web. Les ouvriers pointent depuis leur téléphone (PWA, sans installation d'app).

Capitalise sur l'expertise technique et métier construite avec le projet Pointeuse.

---

## Périmètre MVP

### Inclus
- Pointage clock-in / clock-out par ouvrier, rattaché à un chantier
- Planning semaine : affectation d'ouvriers par chantier et par journée
- Récapitulatif des heures par ouvrier et par chantier (semaine / mois)
- Export PDF pour la paye et la facturation client
- 2 rôles : Patron (admin web) + Ouvrier (mobile PWA)
- Invitation des ouvriers par lien (pas de création de compte complexe)
- Authentification ouvrier par PIN ou lien magique (mobile-first)

### Hors MVP (v2+)
- Gestion des congés et absences
- Conformité Code du Travail (déjà implémentée dans Pointeuse)
- Rapports AI automatiques
- Multi-entreprises / mode revendeur
- Facturation client complète

---

## Architecture

### Stack
- **Frontend / Backend :** Next.js (App Router) + TypeScript
- **ORM / BDD :** Prisma + PostgreSQL
- **Auth :** NextAuth.js — email/password pour le patron, lien magique ou PIN pour les ouvriers
- **Styles :** TailwindCSS
- **PDF :** @react-pdf/renderer (côté client)
- **Paiement :** Stripe (abonnement Pro)

### Modèles de données

```prisma
model Company {
  id        String   @id @default(cuid())
  name      String
  users     User[]
  projects  Project[]
  plan      Plan     @default(FREE)
  createdAt DateTime @default(now())
}

model User {
  id         String    @id @default(cuid())
  email      String?   @unique
  pin        String?   // ouvriers sans email
  role       Role      // PATRON | OUVRIER
  company    Company   @relation(fields: [companyId], references: [id])
  companyId  String
  timeLogs   TimeLog[]
  assignments Assignment[]
}

model Project {
  id          String    @id @default(cuid())
  name        String
  address     String?
  status      ProjectStatus @default(EN_COURS)
  company     Company   @relation(fields: [companyId], references: [id])
  companyId   String
  assignments Assignment[]
  timeLogs    TimeLog[]
  startDate   DateTime?
  endDate     DateTime?
}

model Assignment {
  id        String   @id @default(cuid())
  user      User     @relation(fields: [userId], references: [id])
  userId    String
  project   Project  @relation(fields: [projectId], references: [id])
  projectId String
  date      DateTime
}

model TimeLog {
  id        String   @id @default(cuid())
  user      User     @relation(fields: [userId], references: [id])
  userId    String
  project   Project  @relation(fields: [projectId], references: [id])
  projectId String
  clockIn   DateTime
  clockOut  DateTime?
  date      DateTime
}

enum Role { PATRON OUVRIER }
enum ProjectStatus { EN_COURS TERMINE }
enum Plan { FREE PRO }
```

### Routes principales
- `/` — landing page + pricing
- `/login` — connexion patron
- `/dashboard` — vue patron (chantiers, ouvriers, planning)
- `/dashboard/projects` — gestion des chantiers
- `/dashboard/team` — gestion des ouvriers
- `/dashboard/reports` — récapitulatifs + exports PDF
- `/clock` — page de pointage ouvrier (mobile PWA, accès par lien)

### API Routes
- `GET/POST /api/clock` — état du pointage + actions (clock-in/out)
- `GET /api/projects` — liste des chantiers de la company
- `GET /api/reports/[period]` — récapitulatif heures
- `POST /api/invite` — création de lien d'invitation ouvrier
- `POST /api/stripe/webhook` — gestion abonnement

---

## Monétisation

| Plan | Prix | Limites |
|------|------|---------|
| Gratuit | 0 € | 1 chantier, 3 ouvriers |
| Pro | 39 €/mois | Illimité |

Paiement via Stripe. Pas d'engagement, résiliation à tout moment.

---

## Distribution & Go-to-market

**Canaux prioritaires :**
1. Groupes Facebook BTP (Artisans du BTP, Plombiers de France, etc.) — post de lancement + démo vidéo 60s
2. LinkedIn — contenu ciblé gérants PME BTP / chefs de chantier
3. Bouche-à-oreille — les premiers clients comme vecteurs de croissance

**Plan de lancement :**
- Semaines 1–4 : build MVP
- Semaines 5–6 : 5 bêta-testeurs gratuits, itération sur retours terrain
- Semaines 7–12 : lancement public (IndieHackers + ProductHunt), objectif 20 clients payants (~780 €/mois)

---

## Objectifs 90 jours

- 20 clients payants Pro → ~780 €/mois
- NPS positif sur les bêta-testeurs
- Zéro bug bloquant sur le flux de pointage mobile
