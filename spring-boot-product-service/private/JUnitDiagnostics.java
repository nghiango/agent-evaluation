import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import org.junit.platform.launcher.*;
import org.junit.platform.launcher.listeners.SummaryGeneratingListener;

// Loaded only by the separate diagnostic replay in a fresh container.
public final class JUnitDiagnostics extends SummaryGeneratingListener {
    private static String category(Throwable error) {
        if (error instanceof AssertionError) return "assertion";
        for (int i=0; error!=null && i<12; i++,error=error.getCause()) {
            if (error instanceof java.sql.SQLException) return "database";
            if (error instanceof org.springframework.beans.BeansException) return "spring_context";
            if (error instanceof org.junit.jupiter.api.extension.ParameterResolutionException) return "parameter";
            if (error instanceof LinkageError) return "linkage";
            if (error instanceof java.util.concurrent.TimeoutException) return "timeout";
        }
        return "exception";
    }

    @Override public void testPlanExecutionFinished(TestPlan plan) {
        super.testPlanExecutionFinished(plan);
        try {
            var s=getSummary();
            var errors=new ArrayList<Map<String,String>>();
            for (var f:s.getFailures()) {
                var id=f.getTestIdentifier();
                var hash=MessageDigest.getInstance("SHA-256").digest(id.getUniqueId().getBytes(StandardCharsets.UTF_8));
                errors.add(Map.of("id",HexFormat.of().formatHex(hash),"kind",category(f.getException()),
                        "level",id.isTest()?"test":"container"));
                if (errors.size()==32) break;
            }
            var record=Map.of("discovered",s.getTestsFoundCount(),"executed",s.getTestsStartedCount(),
                "passed",s.getTestsSucceededCount(),"failed",s.getTestsFailedCount(),
                "skipped",s.getTestsSkippedCount(),"aborted",s.getTestsAbortedCount(),
                "containerFailures",s.getContainersFailedCount(),"failures",errors);
            System.err.println("JUNIT_V1 "+new com.fasterxml.jackson.databind.ObjectMapper().writeValueAsString(record));
        } catch (Exception ignored) {
            System.err.println("JUNIT_V1 unavailable");
        }
    }
}
