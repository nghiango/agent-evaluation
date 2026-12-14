"""Synthetic solutions and mutations only for the private verifier."""
HEAD = '''package com.example.product;
import org.springframework.web.bind.annotation.*;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Service;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import java.math.BigDecimal;
import java.util.*;

@RestController
class Endpoint {
    private final Operations ops;
    Endpoint(Operations ops) { this.ops=ops; }
'''
STORE = '''
@Service
class Operations {
    private final JdbcTemplate db;
    Operations(JdbcTemplate db) { this.db=db; }
'''
PRODUCT = '''
    record Input(Long id,String name,String description,BigDecimal price) {}
    record View(Long id,String name,BigDecimal price) {}
    @PostMapping("/api/products")
    ResponseEntity<?> create(@RequestBody Input input) {
        return ops.create(input);
    }
}
''' + STORE + '''
    ResponseEntity<?> create(Endpoint.Input x) {
        if(x.id()==null || x.id()<=0 || x.name()==null || x.name().isBlank()
            || x.price()==null || x.price().signum()<=0) return ResponseEntity.badRequest().build();
        db.update("insert into product(id,name,description,price,created_at) values(?,?,?,?,CURRENT_TIMESTAMP)",
            x.id(),x.name(),x.description(),x.price());
        return ResponseEntity.status(201).body(new Endpoint.View(x.id(),x.name(),x.price()));
    }
}
'''
ORDER = '''
    record Input(long productId,int quantity) {}
    @PostMapping("/api/orders")
    synchronized ResponseEntity<?> create(@RequestBody Input x,@RequestHeader("Idempotency-Key") String key) {
        return ops.create(x,key);
    }
}
''' + STORE + '''
    @jakarta.annotation.PostConstruct
    void init() { db.execute("create unique index if not exists key_idx on purchase_order(request_key)"); }
    @Transactional
    public ResponseEntity<?> create(Endpoint.Input x,String key) {
        if(key.isBlank() || x.quantity()<=0) return ResponseEntity.badRequest().build();
        var ids=db.queryForList("select id from purchase_order where request_key=?",Long.class,key);
        if(!ids.isEmpty()) {
            long id=ids.getFirst();
            if(db.queryForObject("select count(*) from order_line where order_id=? and product_id=? and quantity=?",
                Integer.class,id,x.productId(),x.quantity())==0) return ResponseEntity.status(409).build();
            return ResponseEntity.ok(Map.of("id",id));
        }
        db.update("insert into purchase_order(request_key) values(?)",key);
        long id=db.queryForObject("select id from purchase_order where request_key=?",Long.class,key);
        db.update("insert into order_line values(?,?,?)",id,x.productId(),x.quantity());
        return ResponseEntity.status(201).body(Map.of("id",id));
    }
}
'''
STOCK = '''
    record Input(long productId,int quantity) {}
    @PostMapping("/api/reservations")
    ResponseEntity<?> reserve(@RequestBody Input x) { return ops.reserve(x); }
}
''' + STORE + '''
    @Transactional
    public ResponseEntity<?> reserve(Endpoint.Input x) {
        if(x.quantity()<=0) return ResponseEntity.badRequest().build();
        if(db.update("update stock set available=available-? where product_id=? and available>=?",
            x.quantity(),x.productId(),x.quantity())==0) return ResponseEntity.status(409).build();
        db.update("insert into reservation(product_id,quantity) values (?,?)",x.productId(),x.quantity());
        return ResponseEntity.status(201).build();
    }
}
'''
TEST = '''package com.example.product;
class SubmissionTest {
    @org.junit.jupiter.api.Test void endpointRegistered() {
        org.junit.jupiter.api.Assertions.assertTrue(Endpoint.class.isAnnotationPresent(
            org.springframework.web.bind.annotation.RestController.class));
    }
}
'''

def examples(n,main,test,source):
    target={2:'created',3:'order',4:'largeBudget',5:'reserved'}[n]
    yield 'starter',{},target
    name=main+('Catalog.java' if n==4 else 'Endpoint.java')
    if n==4:
        prefix=source[name].split('@RestController')[0].replace(
            '    List<Listing> find','    @org.springframework.data.jpa.repository.EntityGraph(attributePaths="supplier")\n    List<Listing> find')
        code=prefix+HEAD[HEAD.index('@RestController'):]+'''
    @GetMapping("/api/catalog")
    List<Operations.Entry> catalog() { return ops.active(); }
}
@org.springframework.stereotype.Service
class Operations {
    final Listings listings;
    Operations(Listings listings) { this.listings=listings; }
    public record Entry(Long id,String title,String supplier) {}
    @Transactional(readOnly=true)
    public List<Entry> active() {
        return listings.findByActiveTrueOrderById().stream()
            .map(x -> new Entry(x.id,x.title,x.supplier.getName())).toList();
    }
}
'''
    else:
        code=HEAD+{2:PRODUCT,3:ORDER,5:STOCK}[n]
    good={name:code,test+'SubmissionTest.java':TEST}
    yield 'positive',good,None
    field=code.replace('private final Operations ops;', '@org.springframework.beans.factory.annotation.Autowired Operations ops;').replace('Endpoint(Operations ops) { this.ops=ops; }','')
    yield 'field',{**good,name:field},'injection'
    old,new,criterion={
        2:('signum()<=0','signum()<0','validation'),
        3:('@Transactional','','rollback'),
        4:('@org.springframework.data.jpa.repository.EntityGraph(attributePaths="supplier")','','largeBudget'),
        5:('@Transactional','','rollback')
    }[n]
    assert old in code
    yield 'defect',{**good,name:code.replace(old,new)},criterion
    if n==3:
        yield 'noUnique',{**good,name:code.replace('create unique index','create index')},'uniqueKey'
    if n==5:
        unsafe=code.replace(' and available>=?",','",').replace('x.quantity(),x.productId(),x.quantity()', 'x.quantity(),x.productId()')
        yield 'oversell',{**good,name:unsafe},'race'
