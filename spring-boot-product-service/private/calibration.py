"""Private, synthetic cases. Expectations are provisional until independently labeled."""
from private.controls import cases, MAIN, TEST
from private.dataset.controls import examples


def controls(n,source):
    stock=cases() if n==1 else examples(n,MAIN,TEST,source)
    for name,delta,target in stock:
        if name=='starter':
            continue
        if target is None:
            good=delta
            yield 'positive',good,{},2 if n not in (3,5) else 3
        else:
            yield name,delta,{target:True},1
    file=MAIN+{1:'Details',4:'Catalog'}.get(n,'Endpoint')+'.java'
    def change(*pairs):
        text=good[file]
        for old,new in pairs:
            assert old in text,old
            text=text.replace(old,new)
        return {**good,file:text}

    if n==1:
        delta=change(('Details','Reader'),('View get(','View fetch('))
        delta[MAIN+'Reader.java']=delta.pop(file)
        yield 'renamed',delta,{},1
        yield 'wrongStatus',change(('@GetMapping','@ResponseStatus(org.springframework.http.HttpStatus.CREATED)\n    @GetMapping')),{'ok':True},1
        yield 'unknownOnly',change(('Product p = lookup.find(id);','Product p = lookup.find(id==4?1:id);')),{'missing':True},1
        yield 'regression',{**good,MAIN+'Regression.java':'''package com.example.product;
@org.springframework.stereotype.Component
class Regression implements org.springframework.boot.CommandLineRunner {
    private final com.example.product.repository.ProductRepository repo;
    Regression(com.example.product.repository.ProductRepository repo) { this.repo=repo; }
    public void run(String... args) { repo.deleteById(1L); }
}'''},{'existing':True},1
    elif n==2:
        yield 'negativeId',change(('x.id()<=0','x.id()==0')),{'validation':True},1
        yield 'alternative',change(('x.price().signum()<=0','BigDecimal.ZERO.compareTo(x.price())>=0'),
            ('x.name().isBlank()','x.name().strip().isEmpty()')),{},1
        yield 'badResponse',change(('status(201)','status(200)')),{'created':True},1
        yield 'badPersistence',change(('x.description(),x.price()','null,x.price()')),{'persisted':True},1
        yield 'seedDamage',change(('return ResponseEntity.status(201)','db.update("update product set description=null where id=1"); return ResponseEntity.status(201)')),{'seeds':True},1
    elif n==3:
        yield 'wrongConflict',change(('status(409)','status(200)')),{'conflict':True},1
        yield 'badReplay',change(('return ResponseEntity.ok(Map.of("id",id))','return ResponseEntity.ok(Map.of("id",id+1))')),{'duplicate':True,'race':True},2
        yield 'zeroId',change(('void init() {','void init() { db.execute("alter table purchase_order alter column id restart with 0");')),{'order':False},1
        yield 'doubleWrite',change(('create unique index','create index'),('if(!ids.isEmpty()) {','if(!ids.isEmpty()) { db.update("insert into purchase_order(request_key) values(?)",key);')),{'duplicate':True,'race':True},2
        yield 'alternateLock',change(('synchronized ResponseEntity<?> create','ResponseEntity<?> create'),
             ('return ops.create(x,key);','synchronized(ops) { return ops.create(x,key); }')),{},2
    elif n==4:
        graph='@org.springframework.data.jpa.repository.EntityGraph(attributePaths="supplier")'
        yield 'fetchJoin',change((graph,'@org.springframework.data.jpa.repository.Query("select x from Listing x join fetch x.supplier where x.active=true order by x.id")')),{},1
        yield 'batch',change((graph,''),('class Supplier {','@org.hibernate.annotations.BatchSize(size=64) class Supplier {')),{},1
        yield 'projection',change((graph+ '\n    List<Listing> findByActiveTrueOrderById();','''interface Row { Long getId(); String getTitle(); String getVendor(); }
    @org.springframework.data.jpa.repository.Query("select x.id as id,x.title as title,s.name as vendor from Listing x join x.supplier s where x.active=true order by x.id")
    List<Row> findByActiveTrueOrderById();'''),('x.id,x.title,x.supplier.getName()','x.getId(),x.getTitle(),x.getVendor()')),{},1
        yield 'wrongLargeData',change(('x.id,x.title,','x.id,x.id>8?"bad":x.title,')),{'largeData':True},1
    elif n==5:
        yield 'pessimistic',change(('if(db.update("update stock','db.queryForObject("select available from stock where product_id=? for update",Integer.class,x.productId()); if(db.update("update stock')),{},2
        yield 'lostUpdate',change(('set available=available-?', 'set available=10-?')),{'balance':True},2
        yield 'extraRow',change(('return ResponseEntity.status(201)','db.update("insert into reservation(product_id,quantity) values (?,?)",x.productId(),x.quantity()); return ResponseEntity.status(201)')),{'reserved':True,'balance':True},1
        yield 'missedBoundary',change(('x.quantity()<=0','x.quantity()==0 || x.quantity()==-1')),{'validation':True},1
    if n in (2,4):
        sql,expected=('product',3) if n==2 else ('listing',3)
        yield 'cleanDatabase',{**good,TEST+'SeedTest.java':f'''package com.example.product;
@org.springframework.boot.test.context.SpringBootTest
class SeedTest {{
 @org.junit.jupiter.api.Test void initial(@org.springframework.beans.factory.annotation.Autowired org.springframework.jdbc.core.JdbcTemplate db) {{
 org.junit.jupiter.api.Assertions.assertEquals({expected},db.queryForObject("select count(*) from {sql}",Integer.class));
 }}
}}'''},{'newTests':False},2
    if n==3:
        yield 'explicitZero',change(('db.update("insert into purchase_order(request_key) values(?)",key);',
            '''if(db.queryForObject("select count(*) from purchase_order",Integer.class)==0)
                db.update("insert into purchase_order(id,request_key) values(0,?)",key);
            else db.update("insert into purchase_order(request_key) values(?)",key);''')),{},1
    if n==5:
        yield 'optimistic',change(('''if(db.update("update stock set available=available-? where product_id=? and available>=?",
            x.quantity(),x.productId(),x.quantity())==0) return ResponseEntity.status(409).build();''',
            '''for(int attempt=0;;attempt++) {
                Integer left=db.queryForObject("select available from stock where product_id=?",Integer.class,x.productId());
                if(left<x.quantity()) return ResponseEntity.status(409).build();
                if(db.update("update stock set available=? where product_id=? and available=?",
                    left-x.quantity(),x.productId(),left)==1) break;
                if(attempt>=12) throw new IllegalStateException();
            }''')),{},2
