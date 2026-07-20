# User login: database schema

We need a persistent store for user accounts so that people can log in to
the application.

## Description

Add a `users` table (or equivalent schema) with at minimum: a unique
identifier, an email address (unique), and a securely hashed password. The
schema should be created via a migration or setup script that can be run
against a fresh database, and should include a small persistence test that
proves a user row can be inserted and read back.

## Acceptance criteria

- A `users` table/schema exists with a unique identifier, unique email, and
  a hashed password column (never store plaintext passwords).
- A migration or setup script creates the schema from nothing.
- A persistence test inserts a user and reads it back successfully.
