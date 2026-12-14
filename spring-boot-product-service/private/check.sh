#!/bin/sh
set -eu
cd /work
mkdir /tmp/main /tmp/tests
find src/main/java -name '*.java' -print > /tmp/sources
find src/test/java -name '*.java' -print > /tmp/test-sources
if ! javac -proc:none -parameters -classpath '/deps/*' -d /tmp/main @/tmp/sources; then
    echo '{"compile":false}'
    exit 0
fi
cp -R src/main/resources/. /tmp/main/
if ! javac -proc:none -parameters -classpath '/deps/*:/tmp/main' -d /tmp/tests @/tmp/test-sources; then
    echo '{"compile":false}'
    exit 0
fi
export HOME=/tmp
# Reserve stdout for the controller's final machine-readable observation.
java -Xmx512m -Duser.home=/tmp -cp '/probe:/deps/*:/tmp/main:/tmp/tests' Probe || exit 2
