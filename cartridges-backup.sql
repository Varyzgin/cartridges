--
-- PostgreSQL database dump
--

\restrict IXgdDsRGBzKGHqqxWgsYVe6QWzhNaLICtNaQorTj99jyhI3BgL6wDn1UATMrfMh

-- Dumped from database version 16.16 (Debian 16.16-1.pgdg13+1)
-- Dumped by pg_dump version 16.16 (Debian 16.16-1.pgdg13+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: balances; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.balances (
    stock_type_id integer NOT NULL,
    location_id integer NOT NULL,
    quantity integer NOT NULL,
    CONSTRAINT balances_quantity_check CHECK ((quantity >= 0))
);


--
-- Name: groups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.groups (
    id integer NOT NULL,
    name text NOT NULL
);


--
-- Name: groups_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.groups_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: groups_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.groups_id_seq OWNED BY public.groups.id;


--
-- Name: locations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.locations (
    id integer NOT NULL,
    name text NOT NULL,
    kind text NOT NULL,
    parent_id integer,
    active boolean DEFAULT true NOT NULL,
    sort_order integer DEFAULT 0 NOT NULL,
    width_weight double precision DEFAULT 1 NOT NULL,
    is_refill boolean DEFAULT false NOT NULL,
    CONSTRAINT locations_kind_check CHECK ((kind = ANY (ARRAY['auditorium'::text, 'cabinet'::text, 'shelf'::text, 'cell'::text])))
);


--
-- Name: locations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.locations_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: locations_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.locations_id_seq OWNED BY public.locations.id;


--
-- Name: models; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.models (
    id integer NOT NULL,
    name text NOT NULL,
    group_id integer,
    active boolean DEFAULT true NOT NULL
);


--
-- Name: models_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.models_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: models_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.models_id_seq OWNED BY public.models.id;


--
-- Name: operations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.operations (
    id bigint NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    kind text NOT NULL,
    person text,
    department text,
    room text,
    returned_model_id integer,
    issued_model_id integer,
    stock_type_id integer,
    location_id integer,
    quantity integer DEFAULT 1 NOT NULL,
    note text
);


--
-- Name: operations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.operations_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: operations_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.operations_id_seq OWNED BY public.operations.id;


--
-- Name: refill_balances; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.refill_balances (
    model_id integer NOT NULL,
    location_id integer NOT NULL,
    quantity integer NOT NULL,
    CONSTRAINT refill_balances_quantity_check CHECK ((quantity >= 0))
);


--
-- Name: stock_types; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.stock_types (
    id integer NOT NULL,
    name text NOT NULL,
    group_id integer,
    model_id integer,
    active boolean DEFAULT true NOT NULL,
    CONSTRAINT stock_types_check CHECK (((group_id IS NULL) <> (model_id IS NULL)))
);


--
-- Name: stock_types_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.stock_types_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: stock_types_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.stock_types_id_seq OWNED BY public.stock_types.id;


--
-- Name: groups id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.groups ALTER COLUMN id SET DEFAULT nextval('public.groups_id_seq'::regclass);


--
-- Name: locations id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locations ALTER COLUMN id SET DEFAULT nextval('public.locations_id_seq'::regclass);


--
-- Name: models id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.models ALTER COLUMN id SET DEFAULT nextval('public.models_id_seq'::regclass);


--
-- Name: operations id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operations ALTER COLUMN id SET DEFAULT nextval('public.operations_id_seq'::regclass);


--
-- Name: stock_types id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_types ALTER COLUMN id SET DEFAULT nextval('public.stock_types_id_seq'::regclass);


--
-- Data for Name: balances; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.balances (stock_type_id, location_id, quantity) FROM stdin;
25	8	4
7	7	4
29	9	5
9	11	1
8	11	1
158	16	2
52	17	1
51	17	2
56	18	2
59	19	3
61	20	1
63	20	2
60	20	1
62	20	1
65	21	2
66	21	1
67	21	2
64	21	3
\.


--
-- Data for Name: groups; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.groups (id, name) FROM stdin;
1	HP / Canon: 285A / 325 / CB435A / CB436A / 712 / 725
2	HP / Canon: Q2612A / FX10 / 703
3	HP / Canon: CF208F / CF280A / CE505A
4	HP / Canon: CF283A / CF283X / 737
5	HP / Canon: 278A / 728
6	Kyocera: TK1200
\.


--
-- Data for Name: locations; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.locations (id, name, kind, parent_id, active, sort_order, width_weight, is_refill) FROM stdin;
1	База	auditorium	\N	t	0	1	f
3	A	shelf	2	t	0	1	f
4	B	shelf	2	t	1	1	f
5	C	shelf	2	t	2	1	f
10	Компьютер	cell	3	t	0	3.028450297537053	f
11	1	cell	3	t	1	0.9	f
9	3	cell	4	t	2	0.6793873968241473	f
7	1	cell	4	t	0	1.617782930733552	f
8	2	cell	4	t	1	0.6992877381065935	f
6	X	cell	5	t	0	4.44216796875	t
2	Левый стеллаж	cabinet	1	t	0	1	f
12	Правый стеллаж	cabinet	1	t	1	1	f
13	A	shelf	12	t	0	1	f
14	B	shelf	12	t	1	1	f
15	C	shelf	12	t	2	1	f
16	2	cell	13	t	0	1	f
17	3	cell	13	t	1	1	f
18	4	cell	14	t	0	1	f
19	5	cell	14	t	1	1	f
20	6	cell	14	t	2	1	f
21	1	cell	15	t	0	1	f
\.


--
-- Data for Name: models; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.models (id, name, group_id, active) FROM stdin;
1	725	1	t
2	285A	1	t
3	325	1	t
4	CB435A	1	t
5	CB436A	1	t
6	712	1	t
7	D111	\N	t
8	D108S	\N	t
9	Q2612A	2	t
10	FX10	2	t
11	703	2	t
12	CF208F	3	t
13	CF280A	3	t
14	CE505A	3	t
16	TN1075	\N	t
17	TK3160	\N	t
18	CF283A	4	t
19	CF283X	4	t
20	737	4	t
21	278A	5	t
22	728	5	t
23	CF259X	\N	t
24	C7115A	\N	t
25	Q5949A	\N	t
26	CF230X	\N	t
27	TLR5220	\N	t
28	PC211	\N	t
29	PC211EV	\N	t
30	TL5120	\N	t
15	TK1200	6	t
\.


--
-- Data for Name: operations; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.operations (id, created_at, kind, person, department, room, returned_model_id, issued_model_id, stock_type_id, location_id, quantity, note) FROM stdin;
1	2026-12-09 11:19:49.69405+00	catalog_change	\N	\N	\N	\N	1	\N	\N	0	Изменена группа модели
2	2026-12-09 11:19:49.69405+00	catalog_change	\N	\N	\N	\N	2	\N	\N	0	Изменена группа модели
3	2026-12-09 11:19:49.69405+00	catalog_change	\N	\N	\N	\N	3	\N	\N	0	Изменена группа модели
4	2026-12-09 11:19:49.69405+00	catalog_change	\N	\N	\N	\N	4	\N	\N	0	Изменена группа модели
5	2026-12-09 11:19:49.69405+00	catalog_change	\N	\N	\N	\N	5	\N	\N	0	Изменена группа модели
6	2026-12-09 11:19:49.69405+00	catalog_change	\N	\N	\N	\N	6	\N	\N	0	Изменена группа модели
7	2026-12-09 11:28:54.280002+00	catalog_change	\N	\N	\N	\N	\N	9	9	0	Отменено назначение ячейки
8	2026-12-09 11:28:56.423737+00	catalog_change	\N	\N	\N	\N	\N	8	9	0	Отменено назначение ячейки
9	2026-12-09 11:44:07.4985+00	catalog_change	\N	\N	\N	\N	\N	9	8	0	Отменено назначение ячейки
10	2026-12-09 11:44:08.06656+00	catalog_change	\N	\N	\N	\N	\N	8	8	0	Отменено назначение ячейки
11	2026-12-09 11:44:11.437538+00	catalog_change	\N	\N	\N	\N	\N	7	8	0	Отменено назначение ячейки
12	2026-12-09 11:44:12.844553+00	catalog_change	\N	\N	\N	\N	\N	7	8	0	Отменено назначение ячейки
13	2026-12-09 11:52:51.275938+00	catalog_change	\N	\N	\N	\N	9	\N	\N	0	Изменена группа модели
14	2026-12-09 11:52:51.275938+00	catalog_change	\N	\N	\N	\N	10	\N	\N	0	Изменена группа модели
15	2026-12-09 11:52:51.275938+00	catalog_change	\N	\N	\N	\N	11	\N	\N	0	Изменена группа модели
16	2026-12-09 11:53:30.319964+00	catalog_change	\N	\N	\N	\N	12	\N	\N	0	Изменена группа модели
17	2026-12-09 11:53:30.319964+00	catalog_change	\N	\N	\N	\N	13	\N	\N	0	Изменена группа модели
18	2026-12-09 11:53:30.319964+00	catalog_change	\N	\N	\N	\N	14	\N	\N	0	Изменена группа модели
19	2026-12-09 12:01:41.830601+00	adjustment	\N	\N	\N	\N	3	\N	7	2	0 → 2: 
20	2026-12-09 12:02:01.39565+00	adjustment	\N	\N	\N	\N	6	\N	7	1	2 → 1: 
21	2026-12-09 12:02:17.377283+00	adjustment	\N	\N	\N	\N	4	\N	7	0	1 → 1: 
22	2026-12-09 12:02:43.917987+00	adjustment	\N	\N	\N	\N	4	\N	7	0	1 → 1: 
23	2026-12-09 12:03:05.182726+00	adjustment	\N	\N	\N	\N	9	\N	8	4	0 → 4: 
24	2026-12-09 12:03:40.940457+00	adjustment	\N	\N	\N	\N	14	\N	9	4	0 → 4: 
25	2026-12-09 12:03:50.932654+00	adjustment	\N	\N	\N	\N	13	\N	9	3	4 → 1: 
26	2026-12-09 12:11:12.930485+00	adjustment	\N	\N	\N	\N	14	\N	9	2	1 → 3: 
27	2026-12-09 12:16:06.74291+00	adjustment	\N	\N	\N	\N	3	\N	7	1	1 → 2: 
28	2026-12-09 12:16:17.298338+00	adjustment	\N	\N	\N	\N	3	\N	7	0	2 → 2: 
29	2026-12-09 12:16:19.256599+00	adjustment	\N	\N	\N	\N	3	\N	7	0	2 → 2: 
30	2026-12-09 12:16:19.702749+00	adjustment	\N	\N	\N	\N	3	\N	7	0	2 → 2: 
31	2026-12-09 12:16:20.084803+00	adjustment	\N	\N	\N	\N	3	\N	7	0	2 → 2: 
32	2026-12-09 12:16:20.574476+00	adjustment	\N	\N	\N	\N	3	\N	7	0	2 → 2: 
33	2026-12-09 12:16:20.996305+00	adjustment	\N	\N	\N	\N	3	\N	7	0	2 → 2: 
34	2026-12-09 12:28:25.272871+00	adjustment	\N	\N	\N	\N	\N	7	7	2	2 → 4: 
35	2026-12-09 12:28:40.24526+00	adjustment	\N	\N	\N	\N	\N	7	7	2	4 → 2: 
36	2026-12-09 12:34:51.783316+00	adjustment	\N	\N	\N	\N	\N	7	7	2	2 → 4
37	2026-12-09 12:35:22.393634+00	adjustment	\N	\N	\N	\N	\N	29	9	2	3 → 5
38	2026-12-09 12:35:43.749953+00	adjustment	\N	\N	\N	\N	\N	9	11	1	0 → 1
39	2026-12-09 12:35:43.749953+00	adjustment	\N	\N	\N	\N	\N	8	11	1	0 → 1
40	2026-12-09 12:39:03.623059+00	catalog_change	\N	\N	\N	\N	18	\N	\N	0	Изменена группа модели
41	2026-12-09 12:39:03.623059+00	catalog_change	\N	\N	\N	\N	19	\N	\N	0	Изменена группа модели
42	2026-12-09 12:39:03.623059+00	catalog_change	\N	\N	\N	\N	20	\N	\N	0	Изменена группа модели
43	2026-12-09 12:39:28.964748+00	catalog_change	\N	\N	\N	\N	21	\N	\N	0	Изменена группа модели
44	2026-12-09 12:39:28.964748+00	catalog_change	\N	\N	\N	\N	22	\N	\N	0	Изменена группа модели
45	2026-12-09 13:22:22.303631+00	catalog_change	\N	\N	\N	\N	15	\N	\N	0	Изменена группа модели
46	2026-12-09 13:22:57.990608+00	adjustment	\N	\N	\N	\N	\N	158	16	2	0 → 2
47	2026-12-09 13:23:16.040432+00	adjustment	\N	\N	\N	\N	\N	52	17	1	0 → 1
48	2026-12-09 13:23:16.040432+00	adjustment	\N	\N	\N	\N	\N	51	17	2	0 → 2
49	2026-12-09 13:23:32.537198+00	adjustment	\N	\N	\N	\N	\N	56	18	2	0 → 2
50	2026-12-09 13:23:53.365273+00	adjustment	\N	\N	\N	\N	\N	59	19	3	0 → 3
51	2026-12-09 13:24:15.982225+00	adjustment	\N	\N	\N	\N	\N	61	20	1	0 → 1
52	2026-12-09 13:24:15.982225+00	adjustment	\N	\N	\N	\N	\N	63	20	2	0 → 2
53	2026-12-09 13:24:15.982225+00	adjustment	\N	\N	\N	\N	\N	60	20	1	0 → 1
54	2026-12-09 13:24:15.982225+00	adjustment	\N	\N	\N	\N	\N	62	20	1	0 → 1
55	2026-12-09 13:24:49.938624+00	adjustment	\N	\N	\N	\N	\N	65	21	2	0 → 2
56	2026-12-09 13:24:49.938624+00	adjustment	\N	\N	\N	\N	\N	66	21	1	0 → 1
57	2026-12-09 13:24:49.938624+00	adjustment	\N	\N	\N	\N	\N	67	21	2	0 → 2
58	2026-12-09 13:24:49.938624+00	adjustment	\N	\N	\N	\N	\N	64	21	3	0 → 3
\.


--
-- Data for Name: refill_balances; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.refill_balances (model_id, location_id, quantity) FROM stdin;
\.


--
-- Data for Name: stock_types; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.stock_types (id, name, group_id, model_id, active) FROM stdin;
7	HP / Canon: 285A / 325 / CB435A / CB436A / 712 / 725	1	\N	t
1	725	\N	1	f
2	285A	\N	2	f
3	325	\N	3	f
4	CB435A	\N	4	f
5	CB436A	\N	5	f
6	712	\N	6	f
8	D111	\N	7	t
9	D108S	\N	8	t
25	HP / Canon: Q2612A / FX10 / 703	2	\N	t
22	Q2612A	\N	9	f
23	FX10	\N	10	f
24	703	\N	11	f
29	HP / Canon: CF208F / CF280A / CE505A	3	\N	t
26	CF208F	\N	12	f
27	CF280A	\N	13	f
28	CE505A	\N	14	f
51	TN1075	\N	16	t
52	TK3160	\N	17	t
56	HP / Canon: CF283A / CF283X / 737	4	\N	t
53	CF283A	\N	18	f
54	CF283X	\N	19	f
55	737	\N	20	f
59	HP / Canon: 278A / 728	5	\N	t
57	278A	\N	21	f
58	728	\N	22	f
60	CF259X	\N	23	t
61	C7115A	\N	24	t
62	Q5949A	\N	25	t
63	CF230X	\N	26	t
64	TLR5220	\N	27	t
65	PC211	\N	28	t
66	PC211EV	\N	29	t
67	TL5120	\N	30	t
158	Kyocera: TK1200	6	\N	t
50	TK1200	\N	15	f
\.


--
-- Name: groups_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.groups_id_seq', 6, true);


--
-- Name: locations_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.locations_id_seq', 21, true);


--
-- Name: models_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.models_id_seq', 30, true);


--
-- Name: operations_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.operations_id_seq', 58, true);


--
-- Name: stock_types_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.stock_types_id_seq', 212, true);


--
-- Name: balances balances_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.balances
    ADD CONSTRAINT balances_pkey PRIMARY KEY (stock_type_id, location_id);


--
-- Name: groups groups_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.groups
    ADD CONSTRAINT groups_name_key UNIQUE (name);


--
-- Name: groups groups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.groups
    ADD CONSTRAINT groups_pkey PRIMARY KEY (id);


--
-- Name: locations locations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locations
    ADD CONSTRAINT locations_pkey PRIMARY KEY (id);


--
-- Name: models models_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.models
    ADD CONSTRAINT models_name_key UNIQUE (name);


--
-- Name: models models_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.models
    ADD CONSTRAINT models_pkey PRIMARY KEY (id);


--
-- Name: operations operations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operations
    ADD CONSTRAINT operations_pkey PRIMARY KEY (id);


--
-- Name: refill_balances refill_balances_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refill_balances
    ADD CONSTRAINT refill_balances_pkey PRIMARY KEY (model_id, location_id);


--
-- Name: stock_types stock_types_group_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_types
    ADD CONSTRAINT stock_types_group_id_key UNIQUE (group_id);


--
-- Name: stock_types stock_types_model_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_types
    ADD CONSTRAINT stock_types_model_id_key UNIQUE (model_id);


--
-- Name: stock_types stock_types_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_types
    ADD CONSTRAINT stock_types_pkey PRIMARY KEY (id);


--
-- Name: unique_room_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX unique_room_name ON public.locations USING btree (lower(btrim(name))) WHERE ((kind = 'auditorium'::text) AND active);


--
-- Name: balances balances_location_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.balances
    ADD CONSTRAINT balances_location_id_fkey FOREIGN KEY (location_id) REFERENCES public.locations(id);


--
-- Name: balances balances_stock_type_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.balances
    ADD CONSTRAINT balances_stock_type_id_fkey FOREIGN KEY (stock_type_id) REFERENCES public.stock_types(id);


--
-- Name: locations locations_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locations
    ADD CONSTRAINT locations_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.locations(id);


--
-- Name: models models_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.models
    ADD CONSTRAINT models_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.groups(id);


--
-- Name: operations operations_issued_model_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operations
    ADD CONSTRAINT operations_issued_model_id_fkey FOREIGN KEY (issued_model_id) REFERENCES public.models(id);


--
-- Name: operations operations_location_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operations
    ADD CONSTRAINT operations_location_id_fkey FOREIGN KEY (location_id) REFERENCES public.locations(id);


--
-- Name: operations operations_returned_model_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operations
    ADD CONSTRAINT operations_returned_model_id_fkey FOREIGN KEY (returned_model_id) REFERENCES public.models(id);


--
-- Name: operations operations_stock_type_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operations
    ADD CONSTRAINT operations_stock_type_id_fkey FOREIGN KEY (stock_type_id) REFERENCES public.stock_types(id);


--
-- Name: refill_balances refill_balances_location_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refill_balances
    ADD CONSTRAINT refill_balances_location_id_fkey FOREIGN KEY (location_id) REFERENCES public.locations(id);


--
-- Name: refill_balances refill_balances_model_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refill_balances
    ADD CONSTRAINT refill_balances_model_id_fkey FOREIGN KEY (model_id) REFERENCES public.models(id);


--
-- Name: stock_types stock_types_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_types
    ADD CONSTRAINT stock_types_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.groups(id);


--
-- Name: stock_types stock_types_model_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_types
    ADD CONSTRAINT stock_types_model_id_fkey FOREIGN KEY (model_id) REFERENCES public.models(id);


--
-- PostgreSQL database dump complete
--

\unrestrict IXgdDsRGBzKGHqqxWgsYVe6QWzhNaLICtNaQorTj99jyhI3BgL6wDn1UATMrfMh

