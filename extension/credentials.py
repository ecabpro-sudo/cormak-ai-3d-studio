"""Optional macOS Keychain credentials. Other platforms use session memory."""
import ctypes
import json
import sys

_SERVICE = b"app.cormak.blender.oauth"
_SLOT = b"refresh"
_VOID = ctypes.c_void_p
_IN = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p]


class Keychain:
    def __init__(self):
        self.api = None
        if sys.platform != "darwin":
            return
        try:
            self.api = ctypes.CDLL("/System/Library/Frameworks/Security.framework/Security")
            self.core = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
            self.api.SecKeychainFindGenericPassword.argtypes = _IN + [
                ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(_VOID), ctypes.POINTER(_VOID),
            ]
            self.api.SecKeychainAddGenericPassword.argtypes = _IN + [ctypes.c_uint32, _VOID, ctypes.POINTER(_VOID)]
            self.api.SecKeychainItemModifyAttributesAndData.argtypes = [_VOID, _VOID, ctypes.c_uint32, _VOID]
            self.api.SecKeychainItemFreeContent.argtypes = [_VOID, _VOID]
            self.api.SecKeychainItemDelete.argtypes = [_VOID]
            self.core.CFRelease.argtypes = [_VOID]
            self.core.CFRelease.restype = None
        except (OSError, AttributeError):
            self.api = None

    def _lookup(self, length=None, data=None, item=None):
        return self.api.SecKeychainFindGenericPassword(
            None, len(_SERVICE), _SERVICE, len(_SLOT), _SLOT, length, data, item,
        )

    def load(self):
        if not self.api:
            return None
        length, data = ctypes.c_uint32(), _VOID()
        if self._lookup(ctypes.byref(length), ctypes.byref(data)) != 0:
            return None
        try:
            return json.loads(ctypes.string_at(data, length.value)) if length.value < 2048 else None
        except (ValueError, TypeError):
            return None
        finally:
            self.api.SecKeychainItemFreeContent(None, data)

    def save(self, value):
        if not self.api:
            return False
        raw = json.dumps(value).encode()
        data, item = ctypes.create_string_buffer(raw), _VOID()
        status = self._lookup(item=ctypes.byref(item))
        if status == 0:
            try:
                return self.api.SecKeychainItemModifyAttributesAndData(item, None, len(raw), data) == 0
            finally:
                self.core.CFRelease(item)
        if status == -25300:  # errSecItemNotFound
            return self.api.SecKeychainAddGenericPassword(
                None, len(_SERVICE), _SERVICE, len(_SLOT), _SLOT, len(raw), data, None,
            ) == 0
        return False

    def forget(self):
        if not self.api:
            return
        item = _VOID()
        if self._lookup(item=ctypes.byref(item)) == 0:
            try:
                self.api.SecKeychainItemDelete(item)
            finally:
                self.core.CFRelease(item)
