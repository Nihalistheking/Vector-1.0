// Vector.app. It runs Vector's Python inside this app, so macOS sees one real app
// with its own icon, Dock tile and permissions. VECTOR_HOME and PYTHON_LIB come from build.sh.
#include <dlfcn.h>
#include <stdio.h>
#include <unistd.h>

int main(void) {
    if (chdir(VECTOR_HOME)) {
        fprintf(stderr, "Vector's folder has moved. Run launcher/build.sh again from its new place.\n");
        return 1;
    }
    void *python = dlopen(PYTHON_LIB, RTLD_NOW | RTLD_GLOBAL);
    int (*run)(int, char **) = python ? (int (*)(int, char **))dlsym(python, "Py_BytesMain") : NULL;
    if (!run) {
        fprintf(stderr, "Vector couldn't start Python: %s\n", dlerror());
        return 1;
    }
    char *args[] = {VECTOR_HOME "/.venv/bin/python", "-m", "vector", NULL};
    return run(3, args);
}
