import com.fasterxml.jackson.databind.JsonNode;
import java.util.*;
import java.util.concurrent.*;
import java.util.stream.*;
import java.math.BigDecimal;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.*;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.context.WebApplicationContext;
import org.springframework.web.method.HandlerMethod;
import org.springframework.web.bind.annotation.*;
import org.springframework.core.annotation.AnnotatedElementUtils;
import org.springframework.beans.factory.annotation.Autowired;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;

public class DatasetProbe extends Probe {
    final WebApplicationContext context;
    final JdbcTemplate db;
    final MockMvc mvc;
    final String path;

    DatasetProbe(String task) throws Exception {
        context = (WebApplicationContext) new org.springframework.test.context.TestContextManager(Probe.class)
                .getTestContext().getApplicationContext();
        db = context.getBean(JdbcTemplate.class);
        mvc = MockMvcBuilders.webAppContextSetup(context).build();
        path = "/api/" + switch(task) {
            case "2" -> "products";
            case "3" -> "orders";
            case "4" -> "catalog";
            case "5" -> "reservations";
            default -> throw new IllegalArgumentException();
        };
    }

    record Result(int status, JsonNode data, Class<?> handler) {
        long id() { return data.path("id").isIntegralNumber() ? data.path("id").asLong() : -1; }
        boolean success() { return status==200 || status==201; }
    }

    Result request(String payload, String key) throws Exception {
        var req = payload==null ? get(path) : post(path).contentType("application/json").content(payload);
        if (key!=null) req.header("Idempotency-Key",key);
        MvcResult result;
        try { result=mvc.perform(req).andReturn(); }
        catch (jakarta.servlet.ServletException e) { return new Result(500,json.nullNode(),null); }
        var response=result.getResponse();
        JsonNode data=json.nullNode();
        if (Objects.toString(response.getContentType(),"").contains("json")) {
            try { data=json.readTree(response.getContentAsByteArray()); }
            catch (java.io.IOException ignored) {}
        }
        return new Result(response.getStatus(),data,
                result.getHandler() instanceof HandlerMethod h ? h.getBeanType() : null);
    }

    void architecture(Result r) {
        boolean injected=false, direct=false, serviceDependency=false;
        for (String name:context.getBeanDefinitionNames()) {
            Class<?> type=context.getType(name);
            if (type==null || !type.getName().startsWith(root)) continue;
            type=org.springframework.util.ClassUtils.getUserClass(type);
            for (var f:type.getDeclaredFields()) {
                injected |= AnnotatedElementUtils.hasAnnotation(f,Autowired.class)
                    || Arrays.stream(f.getAnnotations()).anyMatch(a ->
                        Set.of("jakarta.annotation.Resource","jakarta.inject.Inject").contains(a.annotationType().getName()));
                if (type==r.handler) direct |= storage(f.getType());
            }
            if (type==r.handler) for (var ctor:type.getDeclaredConstructors())
                for (var p:ctor.getParameterTypes()) {
                    direct |= storage(p);
                    serviceDependency |= service(p) || Arrays.stream(context.getBeanNamesForType(p))
                        .anyMatch(b -> service(context.getType(b)));
                }
        }
        facts.put("injection",!injected);
        facts.put("noDirect",r.handler!=null && !direct);
        facts.put("serviceConstructor",r.handler!=null && serviceDependency);
    }

    boolean storage(Class<?> type) {
        return repository(type) || javax.sql.DataSource.class.isAssignableFrom(type)
            || jakarta.persistence.EntityManager.class.isAssignableFrom(type)
            || type.getName().startsWith("org.springframework.jdbc.");
    }

    int count(String sql) { return db.queryForObject(sql,Integer.class); }
    String payload(int id,int n) { return "{\"productId\":"+id+",\"quantity\":"+n+"}"; }

    List<Result> burst(int n,String key) throws Exception {
        var barrier=new CyclicBarrier(n);
        try (var pool=Executors.newFixedThreadPool(n)) {
            var futures=new ArrayList<Future<Result>>();
            for (int i=0;i<n;i++) futures.add(pool.submit(() -> {
                barrier.await(10,TimeUnit.SECONDS);
                return request(payload(1,2),key);
            }));
            var results=new ArrayList<Result>();
            for (var f:futures) results.add(f.get(30,TimeUnit.SECONDS));
            return results;
        }
    }

    void products() throws Exception {
        boolean created=true, persisted=true, valid=true, record=true;
        for (int id:List.of(41,57)) {
            String name="Cable"+id, price=id==41?"12.50":"9.99";
            String input="{\"id\":"+id+",\"name\":\""+name+"\",\"price\":"+price;
            body=null;
            var r=request(input+(id==41?",\"description\":\"USB\"}":"}"),null);
            if (id==41) architecture(r);
            record &= body!=null && body.isRecord();
            created &= r.status==201 && r.id()==id && r.data.size()==3 && name.equals(r.data.path("name").textValue())
                    && r.data.path("price").isNumber() && r.data.path("price").decimalValue().compareTo(new BigDecimal(price))==0;
            persisted &= count("select count(*) from product where id="+id+" and name='"+name+"' and price="+price+
                    " and created_at is not null"+(id==41?" and description='USB'":""))==1;
        }
        for (String bad:List.of("{","{}","{\"price\":1,\"name\":\"X\"}","{\"id\":0,\"price\":1,\"name\":\"X\"}",
                "{\"id\":62,\"price\":1}","{\"id\":62,\"name\":\"  \",\"price\":1}",
                "{\"id\":62,\"name\":\"Z\"}","{\"id\":62,\"name\":\"Z\",\"price\":0}",
                "{\"id\":62,\"name\":\"Z\",\"price\":-2}"))
            valid &= request(bad,null).status==400 && count("select count(*) from product")==5;
        facts.put("created",created);
        facts.put("persisted",persisted);
        facts.put("record",record);
        facts.put("validation",valid);
        facts.put("seeds",count("select count(*) from product where (id=1 and name='Keyboard' and price=99.99) or (id=2 and name='Mouse' and price=49.99) or (id=3 and name='Monitor' and price=299.99)")==3);
    }

    boolean stored(String key,long id,int quantity) {
        return count("select count(*) from purchase_order o join order_line l on o.id=l.order_id where request_key='"+
            key+"' and o.id="+id+" and product_id=1 and quantity="+quantity)==1
            && count("select count(*) from purchase_order where request_key='"+key+"'")==1;
    }

    void orders() throws Exception {
        facts.put("validation",request(payload(1,1),null).status==400 && request(payload(1,1)," ").status==400
            && request(payload(1,0),"invalid").status==400 && request(payload(1,-1),"invalid").status==400
            && count("select count(*) from purchase_order")==0);
        var first=request(payload(1,3),"alpha");
        architecture(first);
        facts.put("order",first.status==201 && first.id()>0 && stored("alpha",first.id(),3));
        var again=request("{ \"quantity\":3, \"productId\":1 }","alpha");
        facts.put("duplicate",again.success() && again.id()==first.id() && stored("alpha",first.id(),3));
        facts.put("conflict",request(payload(2,3),"alpha").status==409 && request(payload(1,5),"alpha").status==409
            && stored("alpha",first.id(),3));
        var results=burst(8,"burst");
        long id=results.getFirst().id();
        facts.put("race",id>0 && results.stream().allMatch(r -> r.success() && r.id()==id) && stored("burst",id,2));
        db.execute("alter table order_line add constraint simulate_failure check(quantity<>17)");
        var failed=request(payload(1,17),"retry");
        db.execute("alter table order_line drop constraint simulate_failure");
        boolean clean=!failed.success() && count("select count(*) from purchase_order where request_key='retry'")==0;
        var retry=request(payload(1,17),"retry");
        facts.put("rollback",clean && retry.status==201 && stored("retry",retry.id(),17));
        boolean unique=false;
        try { db.update("insert into purchase_order(id,request_key) values (990001,'alpha')"); }
        catch (org.springframework.dao.DuplicateKeyException expected) { unique=stored("alpha",first.id(),3); }
        facts.put("uniqueKey",unique);
    }

    boolean stock(int id,int left,int rows,int units) {
        return count("select available from stock where product_id="+id)==left &&
            count("select count(*) from reservation where product_id="+id)==rows &&
            count("select coalesce(sum(quantity),0) from reservation where product_id="+id)==units;
    }

    void inventory() throws Exception {
        var r=request(payload(2,3),null);
        architecture(r);
        facts.put("reserved",r.status==201 && stock(2,3,1,3));
        facts.put("validation",request(payload(2,-1),null).status==400 && request(payload(2,0),null).status==400
            && request("{\"productId\":2}",null).status==400 && stock(2,3,1,3));
        facts.put("insufficient",request(payload(2,4),null).status==409 && stock(2,3,1,3));
        var results=burst(12,null);
        facts.put("race",results.stream().filter(x -> x.status==201).count()==5 &&
            results.stream().filter(x -> x.status==409).count()==7);
        facts.put("balance",stock(1,0,5,10) && count("select count(*) from reservation where product_id=1 and quantity=2")==5);
        boolean clean=true;
        for (String table:List.of("reservation","stock")) {
            // Start each fault from a known state even if the previous submission write leaked.
            db.update("delete from reservation where product_id=2");
            db.update("update stock set available=3 where product_id=2");
            db.execute("alter table "+table+" add constraint simulate_failure check("+
                (table.equals("stock")?"available<>2":"quantity<>1")+")");
            var failed=request(payload(2,1),null);
            db.execute("alter table "+table+" drop constraint simulate_failure");
            clean &= !failed.success() && stock(2,3,0,0);
        }
        facts.put("rollback",clean && request(payload(2,1),null).status==201 && stock(2,2,1,1));
    }

    void catalog() throws Exception {
        var stats=context.getBean(jakarta.persistence.EntityManagerFactory.class)
            .unwrap(org.hibernate.SessionFactory.class).getStatistics();
        stats.setStatisticsEnabled(true);
        var loaded = new ArrayList<Long>();
        var factory = context.getBean(jakarta.persistence.EntityManagerFactory.class)
            .unwrap(org.hibernate.engine.spi.SessionFactoryImplementor.class);
        factory.getServiceRegistry().getService(org.hibernate.event.service.spi.EventListenerRegistry.class)
            .appendListeners(org.hibernate.event.spi.EventType.POST_LOAD,
                (org.hibernate.event.spi.PostLoadEventListener) event -> {
                    if (event.getId() instanceof Long id) loaded.add(id);
                });
        boolean bounded=true;
        for(int n:List.of(3,24)) {
            db.update("delete from listing");
            db.update("delete from supplier");
            var expected=json.createArrayNode();
            for(int i=1;i<=n+10;i++) {
                db.update("insert into supplier(id,name) values(?,?)",i,"Supplier"+i);
                db.update("insert into listing(id,title,active,supplier_id) values(?,?,?,?)",i,"Title"+i,i<=n,i);
                if (i<=n) expected.addObject().put("id",i).put("title","Title"+i).put("supplier","Supplier"+i);
            }
            loaded.clear();
            stats.clear();
            var r=request(null,null);
            long queries=stats.getPrepareStatementCount();
            String prefix=n==3?"small":"large";
            facts.put(prefix+"Data",r.status==200 && expected.equals(r.data));
            facts.put(prefix+"Budget",queries>=1 && queries<=2);
            bounded &= stats.getEntityLoadCount()<=2L*n && loaded.stream().allMatch(id -> id>0 && id<=n);
            if(n==3) architecture(r);
        }
        facts.put("boundedLoads",bounded);
    }

    public static void main(String[] args) throws Exception {
        var out=System.out;
        System.setOut(System.err);
        facts.put("compile",true);
        tests(true);
        if (Boolean.TRUE.equals(facts.get("existing"))) {
            var probe=new DatasetProbe(args[0]);
            switch(args[0]) {
                case "2" -> probe.products();
                case "3" -> probe.orders();
                case "4" -> probe.catalog();
                case "5" -> probe.inventory();
                default -> throw new IllegalArgumentException();
            }
        }
        tests(false);
        out.println(json.writeValueAsString(facts));
        System.exit(0);
    }
}
