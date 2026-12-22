-- Apply only to a dedicated DocuMind project. PostgreSQL + pgvector.
begin;
create schema if not exists extensions;
create extension if not exists vector with schema extensions;
create table public.documind_workspaces (
 id uuid primary key default gen_random_uuid(),
 owner_id uuid not null references auth.users(id) on delete cascade default auth.uid(),
 name text not null check (char_length(name) between 1 and 100),
 created_at timestamptz not null default now()
);
create table public.documind_documents (
 id uuid primary key,
 workspace_id uuid not null references public.documind_workspaces(id) on delete cascade,
 name text not null check (char_length(name) between 1 and 255),
 mime text not null check (mime in ('application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document','text/plain','text/markdown')),
 byte_size integer not null check (byte_size between 1 and 5242880),
 sha256 text not null check (sha256 ~ '^[a-f0-9]{64}$'),
 storage_path text not null unique,
 status text not null check (status in ('processing','ready','failed')),
 version int not null check (version > 0),
 created_at timestamptz not null default now(),
 unique(workspace_id,sha256), unique(workspace_id,id,version),
 check (char_length(storage_path) <= 150)
);
create table public.documind_chunks (
 id uuid primary key,
 workspace_id uuid not null,
 document_id uuid not null,
 version integer not null,
 ordinal integer not null check (ordinal between 0 and 299),
 block_index integer not null check(block_index >= 0),
 text text not null check(char_length(text) between 1 and 20000),
 page_start integer check (page_start between 1 and 100),
 page_end integer check (page_end between 1 and 100),
 section_path jsonb not null default '[]' check (jsonb_typeof(section_path)='array'),
 char_start integer not null check(char_start>=0),
 char_end integer not null check(char_end>char_start),
 token_count integer not null check(token_count between 1 and 254),
 text_sha256 text not null check(text_sha256 ~ '^[a-f0-9]{64}$'),
 unique(workspace_id,document_id,version,ordinal),
 unique(workspace_id,document_id,version,id),
 foreign key(workspace_id,document_id,version)
 references public.documind_documents(workspace_id,id,version) on delete cascade,
 check ((page_start is null and page_end is null) or (page_start is not null and page_end is not null and page_end >= page_start))
);
create table public.documind_embeddings (
 workspace_id uuid not null,
 document_id uuid not null,
 version integer not null,
 chunk_id uuid not null,
 model_key text not null check(char_length(model_key) between 1 and 250),
 embedding extensions.vector(384) not null,
 primary key(chunk_id,model_key),
 foreign key(workspace_id,document_id,version,chunk_id)
 references public.documind_chunks(workspace_id,document_id,version,id) on delete cascade,
 check (abs(extensions.vector_norm(embedding)-1.0) < 0.001)
);
create index documind_ws_owner_idx on public.documind_workspaces(owner_id);
create index documind_doc_ws_idx on public.documind_documents(workspace_id);
create index documind_embedding_filter_idx on public.documind_embeddings(workspace_id,model_key);
-- Exact search is the default; HNSW can be added once representative corpus size warrants it.
alter table public.documind_workspaces enable row level security;
alter table public.documind_documents enable row level security;
alter table public.documind_chunks enable row level security;
alter table public.documind_embeddings enable row level security;
revoke all on public.documind_workspaces,public.documind_documents,public.documind_chunks,public.documind_embeddings from public,anon,authenticated;
grant select,insert on public.documind_workspaces to authenticated;
grant update(name) on public.documind_workspaces to authenticated;
grant select,insert,delete on public.documind_documents,public.documind_chunks,public.documind_embeddings to authenticated;
grant update(status,version) on public.documind_documents to authenticated;
create policy dm_workspace_select on public.documind_workspaces for select to authenticated using (owner_id=(select auth.uid()));
create policy dm_workspace_insert on public.documind_workspaces for insert to authenticated with check (owner_id=(select auth.uid()));
create policy dm_workspace_update on public.documind_workspaces for update to authenticated using (owner_id=(select auth.uid())) with check(owner_id=(select auth.uid()));
-- Owner-only for all nested records. Composite FKs also prevent cross-workspace references.
create policy dm_document_owner on public.documind_documents for all to authenticated
 using (exists(select 1 from public.documind_workspaces w where w.id=workspace_id and w.owner_id=(select auth.uid())))
 with check (exists(select 1 from public.documind_workspaces w where w.id=workspace_id and w.owner_id=(select auth.uid()))
 and storage_path=(select auth.uid())::text || '/' || workspace_id::text || '/' || id::text || '/original');
create policy dm_chunk_owner on public.documind_chunks for all to authenticated
 using(exists(select 1 from public.documind_workspaces w where w.id=workspace_id and w.owner_id=(select auth.uid())))
 with check(exists(select 1 from public.documind_workspaces w where w.id=workspace_id and w.owner_id=(select auth.uid())));
create policy dm_embedding_owner on public.documind_embeddings for all to authenticated
 using(exists(select 1 from public.documind_workspaces w where w.id=workspace_id and w.owner_id=(select auth.uid())))
 with check(exists(select 1 from public.documind_workspaces w where w.id=workspace_id and w.owner_id=(select auth.uid())));
-- Preserve the current user's RLS context; avoid SECURITY DEFINER.
create function public.documind_match_vectors(p_workspace uuid,p_model text,p_query extensions.vector(384),p_k integer default 5)
returns table(chunk_id uuid,document_id uuid,version integer,ordinal integer,text text,page_start integer,page_end integer,section_path jsonb,score double precision)
language sql stable security invoker set search_path = '' as $$
 select c.id,c.document_id,c.version,c.ordinal,c.text,c.page_start,c.page_end,c.section_path,
 1-(e.embedding operator(extensions.<=>) p_query) as score
 from public.documind_embeddings e
 join public.documind_chunks c on (c.workspace_id,c.document_id,c.version,c.id)=(e.workspace_id,e.document_id,e.version,e.chunk_id)
 join public.documind_documents d on (d.workspace_id,d.id,d.version)=(c.workspace_id,c.document_id,c.version)
 where e.workspace_id=p_workspace and e.model_key=p_model and d.status='ready'
 and p_query is not null and extensions.vector_norm(p_query)>0
 order by e.embedding operator(extensions.<=>) p_query,c.id
 limit greatest(1,least(coalesce(p_k,5),20));
$$;
revoke all on function public.documind_match_vectors(uuid,text,extensions.vector,integer) from public,anon,authenticated;
grant execute on function public.documind_match_vectors(uuid,text,extensions.vector,integer) to authenticated;
grant usage on schema extensions to authenticated;
-- No public bucket and no overwrite/upsert access. Objects must match an existing owned document.
insert into storage.buckets(id,name,public,file_size_limit,allowed_mime_types)
 values ('documind-private','documind-private',false,5242880,
 array['application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document','text/plain','text/markdown']);
create policy dm_original_insert on storage.objects for insert to authenticated with check (
 bucket_id='documind-private' and exists(select 1 from public.documind_documents d join public.documind_workspaces w on w.id=d.workspace_id
 where d.storage_path=storage.objects.name and w.owner_id=(select auth.uid()) and d.status='processing'));
create policy dm_original_select on storage.objects for select to authenticated using (
 bucket_id='documind-private' and exists(select 1 from public.documind_documents d join public.documind_workspaces w on w.id=d.workspace_id
 where d.storage_path=storage.objects.name and w.owner_id=(select auth.uid())));
create policy dm_original_delete on storage.objects for delete to authenticated using (
 bucket_id='documind-private' and exists(select 1 from public.documind_documents d join public.documind_workspaces w on w.id=d.workspace_id
 where d.storage_path=storage.objects.name and w.owner_id=(select auth.uid())));
commit;
