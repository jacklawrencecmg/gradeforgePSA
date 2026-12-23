"""Release policy boundary. No approved scientific protocol exists yet."""
POLICY_VERSION = "ordinal-unapproved-v1"

def authorize(model, report):
    # Deliberately deny until a versioned, independently approved scientific
    # protocol and its complete evidence evaluator are implemented.
    # Never accept caller-provided validated/passed flags as authorization.
    raise ValueError("Ordinal promotion blocked: mandatory scientific release policy not approved")
