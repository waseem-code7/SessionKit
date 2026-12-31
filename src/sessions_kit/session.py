
class Session:

    def __init__(self, session_id: str, data, is_new: bool):
        self.session_id = session_id
        self.data = data or {}
        self.is_new = is_new
        self.is_active = True
        self.modified = False
        self.needs_new_id = False

    def __getitem__(self, item: str, default: any = None):
        if self.__contains__(item):
            return self.data[item]
        return default

    def __setitem__(self, key, value):
        self.modified = True
        self.data[key] = value

    def __delitem__(self, key):
        self.modified = True
        del self.data[key]

    def __contains__(self, item: str):
        if item in self.data:
            return True
        return False

    def __iter__(self):
        # Without this, iteration falls back to __getitem__, which never raises
        # IndexError, so `for key in session` would loop forever.
        return iter(self.data)

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    def keys(self):
        return self.data.keys()

    def values(self):
        return self.data.values()

    def items(self):
        return self.data.items()

    def __len__(self):
        return len(self.data)

    def __repr__(self):
        return str(self.data)

    def regenerate(self):
        """Move the data to a new session ID at the end of the request.

        Call this at login, so that an ID issued before login stops working.
        """
        self.needs_new_id = True

    def destroy(self):
        self.is_active = False