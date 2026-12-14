"""Private synthetic holdouts. Tuples give expected failed checks, not a solution score."""
from private.controls import MAIN,TEST

DETAILS="""package com.example.product;
import org.springframework.web.bind.annotation.*;
import org.springframework.http.*;
import org.springframework.stereotype.Service;
import com.example.product.repository.ProductRepository;
import java.math.BigDecimal;

record Summary(long id,String name,BigDecimal price) {}
class Absent extends RuntimeException {}
@Service
class Finder {
    private final ProductRepository db;
    Finder(ProductRepository db){this.db=db;}
    public Summary read(long key){
        return db.findById(key).map(p->new Summary(key,p.getName(),p.getPrice()))
            .orElseThrow(Absent::new);
    }
}
@RestController
@RequestMapping("/api/products")
class Resource {
    private final Finder finder;
    Resource(Finder finder){this.finder=finder;}
    @GetMapping("/{key}")
    public Summary read(@PathVariable("key") long key){return finder.read(key);}
    LOCAL
}
GLOBAL
"""
TEST_DETAIL="""package com.example.product;
class FinderTest {
    @org.junit.jupiter.api.Test void absent(){
        var type=com.example.product.repository.ProductRepository.class;
        var db=type.cast(java.lang.reflect.Proxy.newProxyInstance(type.getClassLoader(),
            new Class<?>[]{type},(proxy,method,args)->java.util.Optional.empty()));
        org.junit.jupiter.api.Assertions.assertThrows(Absent.class,()->new Finder(db).read(55));
    }
}
"""
HANDLER="""@ExceptionHandler(Absent.class)
    public ResponseEntity<String> absent(){return ResponseEntity.status(404).body("No matching item");}"""


def details():
    rest='@RestControllerAdvice(assignableTypes=Resource.class) class Mapper { '+HANDLER+' }'
    classic='@ControllerAdvice class Mapping { '+HANDLER+' }'
    unused='@RestControllerAdvice class Other { @ExceptionHandler(ArithmeticException.class) ResponseEntity<Void> other(){return ResponseEntity.badRequest().build();} }'
    for name,local,global_,failed in [
        ('scoped','',rest,[]),
        ('classic','',classic,['restAdvice']),
        ('gone','',rest.replace('status(404)','status(410)'),['missing','central404']),
        ('shadow',HANDLER,rest,['central404','restAdvice']),
        ('decoy','',classic+'\n'+unused,['restAdvice'])]:
        yield name,{MAIN+'Resource.java':DETAILS.replace('LOCAL',local).replace('GLOBAL',global_),
                    TEST+'FinderTest.java':TEST_DETAIL},failed,2 if name=='classic' else 1


STOCK="""package com.example.product;
import org.springframework.web.bind.annotation.*;
import org.springframework.http.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.stereotype.Service;

record Demand(long productId,int quantity) {
    boolean invalid(){return quantity<1;}
}
@RestController
class Allocation {
    private final Ledger ledger;
    Allocation(Ledger ledger){this.ledger=ledger;}
    @PostMapping("/api/reservations")
    ResponseEntity<Void> allocate(@RequestBody Demand d){
        if(d.invalid())return ResponseEntity.badRequest().build();
        return ResponseEntity.status(ledger.take(d)?201:409).build();
    }
}
@Service
class Ledger {
    private final JdbcTemplate sql;
    Ledger(JdbcTemplate sql){this.sql=sql;}
    @Transactional
    public boolean take(Demand d){
        int left=sql.queryForObject("select available from stock where product_id=? for update",Integer.class,d.productId());
        if(left<d.quantity())return false;
        sql.update("insert into reservation(quantity,product_id) values(?,?)",d.quantity(),d.productId());
        sql.update("update stock set available=? where product_id=?",left-d.quantity(),d.productId());
        return true;
    }
}
"""
TEST_STOCK="""package com.example.product;
class DemandTest {
    @org.junit.jupiter.api.Test void boundaries(){
        org.junit.jupiter.api.Assertions.assertTrue(new Demand(1,0).invalid());
        org.junit.jupiter.api.Assertions.assertFalse(new Demand(1,1).invalid());
    }
}
"""


def inventory():
    for name,src,failed in [
        ('insertFirst',STOCK,[]),
        ('status',STOCK.replace('201:409','201:422'),['insufficient','race']),
        ('partial',STOCK.replace('left-d.quantity()', 'left-(d.quantity()==3?2:d.quantity())'),['reserved']),
        ('negative',STOCK.replace('quantity<1','quantity<1 && quantity!=-3').replace(
            'return ResponseEntity.status(ledger','if(d.quantity()<0)return ResponseEntity.unprocessableEntity().build(); return ResponseEntity.status(ledger'),['validation'])]:
        yield name,{MAIN+'Allocation.java':src,TEST+'DemandTest.java':TEST_STOCK},failed,2 if name in ('partial','insertFirst') else 1
