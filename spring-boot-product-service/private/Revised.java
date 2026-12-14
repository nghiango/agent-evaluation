import java.util.*;
import java.io.PrintStream;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.TestContextManager;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.context.WebApplicationContext;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;

/** Candidate v3 only. No changes to the old probes in recorded images. */
public class Revised extends DatasetProbe {
    static final Map<String,Integer> queries=new LinkedHashMap<>();

    Revised(String task) throws Exception { super(task); }

    static void requireAlso(String key,boolean condition) {
        facts.put(key,Boolean.TRUE.equals(facts.get(key)) && condition);
    }

    static void details() throws Exception {
        Probe.verify();
        var ctx=(WebApplicationContext)new TestContextManager(Probe.class).getTestContext().getApplicationContext();
        var mock=MockMvcBuilders.webAppContextSetup(ctx).build();
        for (long id:List.of(4L,10001L)) {
            try { requireAlso("missing",mock.perform(get("/api/products/"+id)).andReturn().getResponse().getStatus()==404); }
            catch (jakarta.servlet.ServletException ex) { facts.put("missing",false); }
        }
    }

    @Override void products() throws Exception {
        var seeds=db.queryForList("select * from product where id in (1,2,3) order by id");
        super.products();
        for(String input:List.of("{\"id\":-1,\"price\":1,\"name\":\"A\"}",
                "{\"id\":63,\"price\":null,\"name\":\"A\"}","{\"id\":64,\"price\":1,\"name\":null}")) {
            var before=db.queryForList("select * from product order by id");
            requireAlso("validation",request(input,null).status()==400 &&
                before.equals(db.queryForList("select * from product order by id")));
        }
        requireAlso("seeds",seeds.equals(db.queryForList("select * from product where id in (1,2,3) order by id")));
    }

    @Override void inventory() throws Exception {
        super.inventory();
        var before=db.queryForList("select * from stock order by product_id");
        var rows=db.queryForList("select * from reservation order by id");
        requireAlso("validation",request(payload(2,-3),null).status()==400
            && before.equals(db.queryForList("select * from stock order by product_id"))
            && rows.equals(db.queryForList("select * from reservation order by id")));
    }

    // Count statements executed by H2 during the request. Instrumentation queries are excluded.
    @Override Result request(String body,String key) throws Exception {
        if (!path.equals("/api/catalog")) return super.request(body,key);
        db.execute("SET QUERY_STATISTICS FALSE");
        db.execute("SET QUERY_STATISTICS TRUE");
        try {
            var result=super.request(body,key);
            int total=count("select coalesce(sum(execution_count),0) from information_schema.query_statistics " +
                "where upper(sql_statement) not like '%INFORMATION_SCHEMA.QUERY_STATISTICS%' " +
                "and upper(sql_statement) not like 'SET %' and upper(sql_statement) not in ('COMMIT','ROLLBACK')");
            queries.put(queries.isEmpty()?"smallBudget":"largeBudget",total);
            return result;
        } finally { db.execute("SET QUERY_STATISTICS FALSE"); }
    }

    public static void main(String[] args) throws Exception {
        PrintStream out=System.out;
        System.setOut(System.err);
        if(args[0].equals("new")) {
            tests(false);
            System.exit(Boolean.TRUE.equals(facts.get("newTests"))?0:10);
        }
        facts.put("compile",true);
        tests(true);
        if(Boolean.TRUE.equals(facts.get("existing"))) {
            switch(args[0]) {
                case "1" -> details();
                case "2" -> new Revised("2").products();
                case "3" -> new Revised("3").orders();
                case "4" -> {
                    new Revised("4").catalog();
                    queries.forEach((name,n)-> requireAlso(name,n>=1 && n<=2));
                    facts.put("measurements",queries);
                }
                case "5" -> new Revised("5").inventory();
                default -> throw new IllegalArgumentException();
            }
        }
        facts.put("newTests",args[1].equals("0"));
        out.println(json.writeValueAsString(facts));
        System.exit(0);
    }
}
