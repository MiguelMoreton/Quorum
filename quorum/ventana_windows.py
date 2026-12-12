"""Activación de la instancia de escritorio que ya está abierta en esta sesión de Windows."""
import ctypes
import time
from contextlib import contextmanager
from functools import lru_cache
from ctypes import wintypes as wt

from quorum.rutas import BASE
from quorum.marca import NOMBRE as TITULO
APP_ID="Quorum.Escritorio"


def identificar_proceso():
    """Agrupa las ventanas bajo el mismo icono que los accesos de Windows."""
    from win32com.shell import shell
    shell.SetCurrentProcessExplicitAppUserModelID(APP_ID)

@lru_cache(maxsize=None)
def _cargar_icono(ruta, lado):
    from win32con import IMAGE_ICON, LR_LOADFROMFILE
    from win32gui import LoadImage
    return LoadImage(0, ruta, IMAGE_ICON, lado, lado, LR_LOADFROMFILE)


def aplicar_icono_ventana(ventana, archivo):
    """Entrega a Windows las dos resoluciones nativas para el DPI de la ventana."""
    import win32con
    import win32gui
    hwnd = win32gui.GetAncestor(ventana.winfo_id(), win32con.GA_ROOT)
    dpi = _dpi(hwnd)
    for tipo, metrica in ((win32con.ICON_SMALL, win32con.SM_CXSMICON),
                          (win32con.ICON_BIG, win32con.SM_CXICON)):
        lado = _medida_dpi(metrica, dpi)
        hicon = _cargar_icono(str(archivo), lado)
        win32gui.SendMessage(hwnd, win32con.WM_SETICON, tipo, hicon)


_kernel=ctypes.WinDLL("kernel32",use_last_error=True)
_user=ctypes.WinDLL("user32",use_last_error=True)


def _api(library,name,result,*args):
    call=getattr(library,name)
    call.argtypes=args
    call.restype=result
    return call


_dpi=_api(_user,"GetDpiForWindow",wt.UINT,wt.HWND)
_medida_dpi=_api(_user,"GetSystemMetricsForDpi",ctypes.c_int,ctypes.c_int,wt.UINT)
_mutex=_api(_kernel,"CreateMutexW",wt.HANDLE,ctypes.c_void_p,wt.BOOL,wt.LPCWSTR)
_event=_api(_kernel,"CreateEventW",wt.HANDLE,ctypes.c_void_p,wt.BOOL,wt.BOOL,wt.LPCWSTR)
_set=_api(_kernel,"SetEvent",wt.BOOL,wt.HANDLE)
_wait=_api(_kernel,"WaitForSingleObject",wt.DWORD,wt.HANDLE,wt.DWORD)
_close=_api(_kernel,"CloseHandle",wt.BOOL,wt.HANDLE)
_find=_api(_user,"FindWindowW",wt.HWND,wt.LPCWSTR,wt.LPCWSTR)
_iconic=_api(_user,"IsIconic",wt.BOOL,wt.HWND)
_visible=_api(_user,"IsWindowVisible",wt.BOOL,wt.HWND)
_show=_api(_user,"ShowWindowAsync",wt.BOOL,wt.HWND,ctypes.c_int)
_foreground=_api(_user,"SetForegroundWindow",wt.BOOL,wt.HWND)
_popup=_api(_user,"GetLastActivePopup",wt.HWND,wt.HWND)
_thread=_api(_user,"GetWindowThreadProcessId",wt.DWORD,wt.HWND,ctypes.POINTER(wt.DWORD))
_allow_focus=_api(_user,"AllowSetForegroundWindow",wt.BOOL,wt.DWORD)


def _existing_window(title):
    deadline=time.monotonic()+3
    while True:
        window=_find("TkTopLevel",title)
        if window or time.monotonic()>=deadline:
            return window
        time.sleep(0.05)


@contextmanager
def instancia_principal(nombre=r"Local\Quorum",titulo=TITULO):
    """La segunda apertura pide mostrar la primera, incluso si aún está iniciándose."""
    ctypes.set_last_error(0)
    mutex=_mutex(None,False,nombre)
    exists=ctypes.get_last_error()==183  # ERROR_ALREADY_EXISTS
    if not mutex:
        raise ctypes.WinError(ctypes.get_last_error())
    signal=None
    try:
        signal=_event(None,False,False,nombre+".Mostrar")
        if not signal:
            raise ctypes.WinError(ctypes.get_last_error())
        if exists:
            window=_existing_window(titulo)
            if window:
                pid=wt.DWORD()
                _thread(window,ctypes.byref(pid))
                _allow_focus(pid.value)
                if _iconic(window):
                    _show(window,9)  # SW_RESTORE
                elif not _visible(window):
                    _show(window,5)  # SW_SHOW
                popup=_popup(window)
                _foreground(popup if popup and _visible(popup) else window)
            _set(signal)
            yield None
        else:
            yield lambda:_wait(signal,0)==0
    finally:
        if signal:
            _close(signal)
        _close(mutex)


def actualizar_acceso(carpeta, destino):
    """Registra el acceso de Quórum y la identidad que Windows usa para su icono."""
    from pathlib import Path
    from win32com.client import Dispatch
    from win32com.propsys import propsys, pscon
    from win32com.shell import shell, shellcon
    runtime = carpeta / ".venv" / "Scripts" / "pythonw.exe"
    programa = carpeta / "quorum" / "app.py"
    icono = carpeta / "recursos" / "quorum.ico"
    for archivo in (runtime, programa, icono):
        if not archivo.is_file():
            raise FileNotFoundError(archivo)
    escritorio = Dispatch("WScript.Shell")

    def es_propio(acceso):
        ejecutable = Path(acceso.TargetPath)
        directorio = Path(acceso.WorkingDirectory)
        return (ejecutable.is_file() and ejecutable.samefile(runtime)
                and directorio.is_dir() and directorio.samefile(carpeta)
                and acceso.Arguments in ("-X utf8 -m quorum.app", f'-X utf8 "{carpeta / "app.py"}"'))

    enlace = escritorio.CreateShortcut(str(destino))
    if destino.is_file() and not es_propio(enlace):
        raise FileExistsError(f"El acceso ya pertenece a otro programa: {destino}")
    enlace.TargetPath = str(runtime)
    enlace.Arguments = "-X utf8 -m quorum.app"
    enlace.WorkingDirectory = str(carpeta)
    enlace.Description = TITULO
    enlace.IconLocation = str(icono) + ",0"
    enlace.Save()
    propiedades = propsys.SHGetPropertyStoreFromParsingName(str(destino), None, 2, propsys.IID_IPropertyStore)
    propiedades.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType(APP_ID))
    propiedades.Commit()
    del propiedades
    shell.SHChangeNotify(shellcon.SHCNE_UPDATEITEM, shellcon.SHCNF_PATHW, str(destino), None)


if __name__ == "__main__":
    from pathlib import Path
    import sys
    from win32com.shell import shell, shellcon
    # Se respeta la ruta desde la que se instala, incluida una carpeta enlazada.
    ubicacion = Path(sys.argv[1]).absolute() if len(sys.argv) > 1 else BASE
    for ubicacion_windows in (shellcon.CSIDL_DESKTOPDIRECTORY, shellcon.CSIDL_PROGRAMS):
        carpeta = Path(shell.SHGetFolderPath(0, ubicacion_windows, None, 0))
        destino = carpeta / (TITULO + ".lnk")
        actualizar_acceso(ubicacion, destino)
        print(destino)
