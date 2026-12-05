class OrigenRouter:
    def db_for_read(self, model, **hints):
        if model._meta.app_label == "origen":
            return "origen"

    db_for_write = db_for_read

    def allow_migrate(self, db, app_label, **hints):
        if db == "origen" or app_label == "origen":
            return False
