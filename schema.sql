create table if not exists restaurants (
  id text primary key, name text not null, city text not null, cuisine text not null,
  description text not null,          -- untrusted: never sent to the LLM
  lat double precision not null, lng double precision not null,
  rating numeric(2,1) not null, open_hours text not null,
  is_open boolean not null, price_band int not null
);
create table if not exists dishes (
  id text primary key, restaurant_id text not null references restaurants,
  name text not null, veg_type text not null check (veg_type in ('veg','egg','nonveg')),
  jain_friendly boolean not null, spice_level int not null check (spice_level between 0 and 5),
  allergens text[] not null, price int not null check (price > 0),   -- rupees
  prep_minutes int not null, rating numeric(2,1) not null
);
create index if not exists dishes_restaurant on dishes (restaurant_id);

create table if not exists users (
  id bigint generated always as identity primary key,
  email text unique, password_hash text,       -- null for eval users
  diet text not null check (diet in ('veg','jain','eggetarian','nonveg')),
  allergens text[] not null default '{}',
  city text not null, address text not null default '',
  lat double precision, lng double precision,
  budget int not null default 500 check (budget > 0)
);
create table if not exists tokens (
  token_hash text primary key,
  user_id bigint not null references users on delete cascade,
  expires_at timestamptz not null
);
create table if not exists cart_items (
  user_id bigint not null references users on delete cascade,
  dish_id text not null references dishes,
  quantity int not null check (quantity between 1 and 50),
  primary key (user_id, dish_id)
);
create table if not exists confirmations (
  id uuid primary key default gen_random_uuid(),
  user_id bigint not null references users on delete cascade,
  cart_hash text not null, total int not null,
  expires_at timestamptz not null, used_at timestamptz
);
create table if not exists orders (
  id bigint generated always as identity primary key,
  user_id bigint not null references users on delete cascade,
  confirmation_id uuid not null unique references confirmations,  -- one order per yes
  status text not null default 'PLACED' check (status in
    ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED')),
  total int not null, created_at timestamptz not null default now()
);
create index if not exists orders_user on orders (user_id);
create table if not exists order_items (
  order_id bigint not null references orders on delete cascade,
  dish_id text not null references dishes,
  quantity int not null, price int not null,   -- price at time of order
  primary key (order_id, dish_id)
);
