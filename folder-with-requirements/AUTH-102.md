# User login: backend endpoint

Users must be able to log in with an email and password and receive a
session token they can use for subsequent requests.

## Description

Implement a login endpoint that accepts an email and password, verifies the
credentials against the user store, and returns a session token on success
(or a clear error on failure). This depends on the user schema existing
first -- if it does not yet exist when this work starts, request it rather
than inventing your own schema.

## Acceptance criteria

- A login endpoint accepts email + password and returns a session token on
  valid credentials.
- Invalid credentials return a clear error, not a 200 response.
- Passwords are verified against the hashed value, never compared in
  plaintext.
- A backend test exercises both the success and failure paths.
