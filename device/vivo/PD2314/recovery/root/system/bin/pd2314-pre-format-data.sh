#!/system/bin/sh
set -u

daemon=/vendor/bin/mcDriverDaemon

is_mobicore() {
    [ "$(readlink "/proc/$1/exe" 2>/dev/null)" = "$daemon" ]
}

for pid in $(pidof mcDriverDaemon 2>/dev/null); do
    if is_mobicore "$pid"; then
        kill -TERM "$pid" 2>/dev/null || {
            if is_mobicore "$pid"; then exit 1; fi
        }
    fi
done

# A process that has exited may remain in /proc as a zombie, without open files.
attempt=0
while [ "$attempt" -lt 30 ]; do
    active=0
    for pid in $(pidof mcDriverDaemon 2>/dev/null); do
        if is_mobicore "$pid"; then
            active=1
            break
        fi
    done
    [ "$active" -eq 0 ] && exit 0
    attempt=$((attempt + 1))
    sleep 0.1
done

exit 1
