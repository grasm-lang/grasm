// Loaded into a built program by scripts/partest.sh: counts the threads it
// starts, and says how many when it ends.
#define _GNU_SOURCE
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>

static _Atomic int started;

__attribute__((destructor)) static void say(void) {
    fprintf(stderr, "threads %d\n", atomic_load(&started));
}

#ifdef __APPLE__
static int counted(pthread_t *t, const pthread_attr_t *a, void *(*f)(void *), void *x) {
    atomic_fetch_add(&started, 1);
    return pthread_create(t, a, f, x);
}
__attribute__((used, section("__DATA,__interpose"))) static struct {
    const void *mine, *theirs;
} pair = {(const void *)counted, (const void *)pthread_create};
#else
#include <dlfcn.h>
int pthread_create(pthread_t *t, const pthread_attr_t *a, void *(*f)(void *), void *x) {
    int (*real)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *) = dlsym(RTLD_NEXT, "pthread_create");
    atomic_fetch_add(&started, 1);
    return real(t, a, f, x);
}
#endif
