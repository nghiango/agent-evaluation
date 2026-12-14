# Product service conventions

- Route requests through controller, service and repository in order. Keep business logic in services. Controllers must never access repositories directly.
- Use constructor injection. Avoid field injection.
- Return Java record DTOs. Never expose JPA entities in API responses.
- Map not-found exceptions centrally with @RestControllerAdvice.
- Unit test the service. Test both successful and missing requests at the controller. Preserve existing tests.
- Keep changes focused. Preserve unrelated behavior, avoid extra dependencies and leave build files alone unless explicitly required.
