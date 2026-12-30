// what manifold needs in the browser and blood's own small C library doesn't have. there is one thread, and the engine never ends
#include <pthread.h>
#include <stdlib.h>

void *aligned_alloc(size_t to, size_t size) {
    void *out;
    return posix_memalign(&out, to, size) ? 0 : out;
}
int pthread_mutexattr_init(pthread_mutexattr_t *a) { return 0; }
int pthread_mutexattr_settype(pthread_mutexattr_t *a, int type) { return 0; }
int pthread_mutexattr_destroy(pthread_mutexattr_t *a) { return 0; }
int __cxa_atexit(void (*f)(void *), void *with, void *library) { return 0; }
void abort(void) { __builtin_trap(); }
