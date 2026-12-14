FROM gradle:8.11.1-jdk21 AS deps
USER root
WORKDIR /fixture
COPY source/ ./
RUN chmod +x gradlew && ./gradlew --no-daemon clean build && \
    printf "\ntasks.register('copyRuntime', Copy) { from configurations.testRuntimeClasspath; into '/deps' }\n" >> build.gradle && \
    ./gradlew --no-daemon copyRuntime
COPY private/Probe.java /Probe.java
RUN mkdir /probe && javac -proc:none -cp '/deps/*:build/classes/java/main' -d /probe /Probe.java
FROM eclipse-temurin:21-jdk
COPY --from=deps /deps /deps
COPY --from=deps /probe /probe
COPY private/check.sh /check.sh
