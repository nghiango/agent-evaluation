package com.example.product;

import jakarta.persistence.*;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

@Entity
class Supplier {
    @Id Long id;
    String name;
    public String getName() { return name; }
}

@Entity
class Listing {
    @Id Long id;
    String title;
    boolean active;
    @ManyToOne(fetch=FetchType.LAZY) Supplier supplier;
}

interface Listings extends JpaRepository<Listing,Long> {
    List<Listing> findByActiveTrueOrderById();
}

@RestController
public class Catalog {
    private final Listings listings;
    public Catalog(Listings listings) { this.listings = listings; }

    public record Entry(Long id, String title, String supplier) {}

    @Transactional(readOnly=true)
    @GetMapping("/api/catalog")
    public List<Entry> catalog() {
        return listings.findByActiveTrueOrderById().stream()
            .map(x -> new Entry(x.id,x.title,x.supplier.getName())).toList();
    }
}
