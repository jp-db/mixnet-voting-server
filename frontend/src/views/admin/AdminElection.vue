<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { useRouter } from 'vue-router';

import {
  api,
  type AdminElection,
  type AdminQuestion,
  type LifecycleAction,
  type MixnetNode,
  type Provider,
  type QuestionInput,
  type Voter,
} from '../../api.ts';
import MixServersEditor from '../../components/MixServersEditor.vue';
import QuestionsEditor from '../../components/QuestionsEditor.vue';
import StateBadge from '../../components/StateBadge.vue';
import { fromLocalInput, message, toLocalInput, when } from '../../format.ts';
import { session } from '../../session.ts';
import AdminNav from './AdminNav.vue';

const props = defineProps<{ id: string }>();
const router = useRouter();
const election = ref<AdminElection | null>(null);
const nodes = ref<MixnetNode[]>([]);
const voters = ref<Voter[]>([]);
const managers = ref<string[]>([]);
const error = ref('');
const notice = ref('');

// Editable copies (draft only)
const title = ref('');
const description = ref('');
const questions = ref<QuestionInput[]>([]);
const chain = ref<string[]>([]);
const openTo = ref<string[]>([]);
const providers = ref<Provider[]>([]);
const roll = ref('');
const managersText = ref('');
const opensAt = ref('');
const closesAt = ref('');

const draft = computed(() => election.value?.state === 'draft');
/** The voting period can change until the election closes (with limits once frozen). */
const schedulable = computed(() => ['draft', 'keygen', 'frozen', 'open'].includes(election.value?.state ?? ''));
let timer: ReturnType<typeof setInterval> | undefined;

function adopt(e: AdminElection) {
  election.value = e;
  title.value = e.title;
  description.value = e.description;
  questions.value = e.questions.map((q) => ({ ...q.spec, answers: [...q.spec.answers] }));
  chain.value = e.mix_servers.map((m) => m.node);
  openTo.value = [...e.open_to];
  opensAt.value = toLocalInput(e.opens_at);
  closesAt.value = toLocalInput(e.closes_at);
  // Key generation and counting run in the background: poll while they do.
  clearInterval(timer);
  if (e.state === 'keygen' || e.state === 'mixing') timer = setInterval(reload, 3000);
}

async function reload() {
  try {
    adopt(await api.admin.election(props.id));
  } catch (e) {
    error.value = message(e);
  }
}

onMounted(async () => {
  try {
    const [e, n, v, m, p] = await Promise.all([
      api.admin.election(props.id),
      api.admin.nodes(),
      api.admin.voters(props.id),
      api.admin.managers(props.id),
      api.providers(),
    ]);
    providers.value = p;
    adopt(e);
    nodes.value = n;
    voters.value = v;
    managers.value = m;
    managersText.value = m.join('\n');
  } catch (e) {
    error.value = message(e);
  }
});
onUnmounted(() => clearInterval(timer));

async function run(what: string, fn: () => Promise<unknown>) {
  error.value = '';
  notice.value = '';
  try {
    await fn();
    notice.value = what;
  } catch (e) {
    error.value = message(e);
  }
}

const save = () =>
  run('Saved.', async () =>
    adopt(
      await api.admin.update(props.id, {
        title: title.value,
        description: description.value,
        questions: questions.value,
        mix_servers: chain.value,
        open_to: openTo.value,
      }),
    ),
  );

function label(name: string): string {
  return providers.value.find((p) => p.name === name)?.label ?? name;
}

const saveSchedule = () =>
  run('Voting period saved.', async () =>
    adopt(await api.admin.schedule(props.id, fromLocalInput(opensAt.value), fromLocalInput(closesAt.value))),
  );

const scheduleHelp = computed(() => {
  switch (election.value?.state) {
    case 'frozen':
      return 'The times are public now: the opening can only be brought forward; the closing can move to any future time.';
    case 'open':
      return 'Extend the voting time, or end it earlier, by moving the closing time (or close now with the button above).';
    default:
      return 'The election opens and closes by itself at these times, once its keys are in. Leave a time empty to open or close it by hand.';
  }
});

/** The file picked in a file input, which is reset so the same file can be picked again. */
function csvFrom(event: Event): File | null {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0] ?? null;
  input.value = '';
  return file;
}

async function afterRollChange(added: { rows: number; added: number }) {
  voters.value = await api.admin.voters(props.id);
  await reload();
  return `${added.rows} rows read, ${added.added} voters added.`;
}

async function addVoters() {
  error.value = '';
  notice.value = '';
  try {
    notice.value = await afterRollChange(await api.admin.addVotersCsv(props.id, roll.value));
    roll.value = '';
  } catch (e) {
    error.value = message(e);
  }
}

async function uploadVoters(event: Event) {
  const file = csvFrom(event);
  if (!file) return;
  error.value = '';
  notice.value = '';
  try {
    notice.value = await afterRollChange(await api.admin.addVotersCsv(props.id, file));
  } catch (e) {
    error.value = `${file.name}: ${message(e)}`;
  }
}

const saveManagers = () =>
  run('Managers saved.', async () => {
    managers.value = await api.admin.setManagers(props.id, managersText.value.split('\n').map((s) => s.trim()).filter(Boolean));
    managersText.value = managers.value.join('\n');
  });

async function uploadManagers(event: Event) {
  const file = csvFrom(event);
  if (!file) return;
  await run('Managers added.', async () => {
    managers.value = await api.admin.addManagersCsv(props.id, file);
    managersText.value = managers.value.join('\n');
  });
}

async function clone() {
  error.value = '';
  try {
    const copy = await api.admin.clone(props.id);
    await router.push(`/admin/elections/${copy.id}`);
  } catch (e) {
    error.value = message(e);
  }
}

const ACTIONS: { action: LifecycleAction; label: string; when: string[]; confirm?: string }[] = [
  { action: 'freeze', label: 'Freeze and generate keys', when: ['draft'], confirm: 'Questions, mix servers and the voter roll can no longer change once keys exist (unless you unfreeze before opening). Continue?' },
  { action: 'freeze', label: 'Retry key generation', when: ['keygen'] },
  { action: 'unfreeze', label: 'Back to draft', when: ['keygen'] },
  { action: 'open', label: 'Open voting now', when: ['frozen'], confirm: 'Open the election now, before any scheduled opening?' },
  { action: 'close', label: 'Close voting now', when: ['open'], confirm: 'Close the election now? No more ballots will be accepted.' },
  { action: 'count', label: 'Count', when: ['closed'] },
  { action: 'retry-count', label: 'Retry the count', when: ['mixing'] },
  { action: 'publish', label: 'Publish the results', when: ['tallied'], confirm: 'Publish the results, the transcripts and the mix records?' },
];

const actions = computed(() => ACTIONS.filter((a) => election.value && a.when.includes(election.value.state)));

/**
 * Where a question's count is, from its tally: the ballot box first checks
 * every ballot's proof and builds server 0's input, then each mix server in
 * turn decrypts its layer, shuffles and proves both, then the ballot box
 * verifies the whole count. `done` of `total` phases are finished.
 */
function countProgress(q: AdminQuestion): { label: string; done: number; total: number } | null {
  const e = election.value;
  const t = q.tally;
  if (!e || !t || t.state !== 'pending') return null;
  const k = e.mix_servers.length;
  const total = k + 2;
  if (!t.first_batch_key) {
    return { label: "Checking every ballot's proof and preparing the first mix server's input", done: 0, total };
  }
  const mixed = t.steps.filter((s) => s.record_key).length;
  if (mixed < k) {
    const node = e.mix_servers[mixed]?.node ?? `server ${mixed}`;
    return {
      label: `Mix server ${mixed + 1} of ${k} (${node}) is decrypting its layer, shuffling and proving both`,
      done: 1 + mixed,
      total,
    };
  }
  return { label: 'Verifying the whole count (every ballot and every mix server\'s proof)', done: k + 1, total };
}

const counting = computed(() => election.value?.state === 'mixing' && election.value.questions.some((q) => q.tally?.state === 'pending'));
const countFailed = computed(() => election.value?.questions.some((q) => q.tally?.state === 'failed') ?? false);

function act(a: (typeof ACTIONS)[number]) {
  if (a.confirm && !window.confirm(a.confirm)) return;
  return run(`${a.label}: done.`, async () => adopt(await api.admin.act(props.id, a.action)));
}
</script>

<template>
  <AdminNav />
  <p v-if="error" class="error">{{ error }}</p>
  <p v-if="notice" class="success">{{ notice }}</p>
  <template v-if="election">
    <div class="row">
      <h1>{{ election.title }}</h1>
      <StateBadge :state="election.state" />
      <RouterLink v-if="!['draft', 'keygen'].includes(election.state)" :to="`/elections/${id}`">Public page</RouterLink>
      <RouterLink :to="`/admin/elections/${id}/booth`">Try the booth</RouterLink>
      <button v-if="session.me?.can_create" class="link" @click="clone">Clone</button>
    </div>
    <p v-if="election.error" class="error">{{ election.error }}</p>

    <div class="card stack">
      <h2>Lifecycle</h2>
      <p class="muted">
        Created {{ when(election.created_at) }}<template v-if="election.frozen_at"> · keys {{ when(election.frozen_at) }}</template
        ><template v-if="election.opened_at"> · opened {{ when(election.opened_at) }}</template
        ><template v-if="election.closed_at"> · closed {{ when(election.closed_at) }}</template
        ><template v-if="election.tallied_at"> · counted {{ when(election.tallied_at) }}</template
        ><template v-if="election.published_at"> · published {{ when(election.published_at) }}</template>
      </p>
      <p v-if="election.opens_at || election.closes_at" class="muted">
        Scheduled: <template v-if="election.opens_at">opens {{ when(election.opens_at) }}</template
        ><template v-if="election.opens_at && election.closes_at">, </template
        ><template v-if="election.closes_at">closes {{ when(election.closes_at) }}</template>.
      </p>
      <p v-if="election.state === 'keygen'" class="muted"><span class="spinner" aria-hidden="true"></span> The mix servers are generating their keys…</p>
      <div v-if="counting" class="progress-note" role="status">
        <span class="spinner" aria-hidden="true"></span>
        <div>
          <strong>Counting in progress.</strong>
          The mix servers are mixing the ballots one after the other, and every step is verified; this takes a
          few seconds per ballot. This page updates by itself: see <em>Keys and counting</em> below.
        </div>
      </div>
      <div class="row">
        <button
          v-for="a in actions"
          :key="a.action + a.label"
          :class="{ primary: !a.action.includes('un') && !(a.action === 'retry-count' && !countFailed) }"
          @click="act(a)"
        >
          {{ a.label }}
        </button>
      </div>
      <p v-if="election.state === 'mixing'" class="muted">
        <template v-if="countFailed">A question's count failed (see below): fix the cause, then retry the count.</template>
        <template v-else>Retrying is only needed if a count fails or a mix server stays unreachable; the count resumes by itself otherwise.</template>
      </p>
    </div>

    <form v-if="schedulable" class="card stack" @submit.prevent="saveSchedule">
      <h2>Voting period</h2>
      <div class="row">
        <label>
          <span>Opens</span>
          <input v-model="opensAt" type="datetime-local" :disabled="election.state === 'open'" />
        </label>
        <label><span>Closes</span><input v-model="closesAt" type="datetime-local" /></label>
      </div>
      <p class="muted">{{ scheduleHelp }} Times are in this browser's time zone.</p>
      <div class="row">
        <button class="primary">Save the voting period</button>
        <button v-if="draft" type="button" @click="opensAt = ''; closesAt = ''">Clear</button>
      </div>
    </form>

    <form class="card stack" @submit.prevent="save">
      <h2>Election</h2>
      <label><span>Title</span><input v-model="title" :disabled="!draft" required /></label>
      <label><span>Description</span><textarea v-model="description" :disabled="!draft" rows="2" /></label>
      <fieldset class="plain">
        <legend class="muted">Besides the voter roll, everyone who logs in with:</legend>
        <label v-for="p in providers" :key="p.name" class="choice">
          <input v-model="openTo" type="checkbox" :value="p.name" :disabled="!draft" />
          {{ p.label }}
        </label>
        <p class="muted">may vote. They join the roll themselves when they first vote, also after the election is frozen.</p>
      </fieldset>
      <h3>Questions</h3>
      <QuestionsEditor v-model="questions" :disabled="!draft" />
      <h3>Mix servers</h3>
      <MixServersEditor v-model="chain" :nodes="nodes" :disabled="!draft" />
      <button v-if="draft" class="primary">Save</button>
    </form>

    <div class="card stack" v-if="election.questions.some((q) => q.keys.length || q.tally)">
      <h2>Keys and counting</h2>
      <div v-for="q in election.questions" :key="q.id" class="stack">
        <h3>{{ q.index + 1 }}. {{ q.spec.title }}</h3>
        <p v-if="q.crypto_id" class="muted">evmlr election id <code>{{ q.crypto_id }}</code></p>
        <table v-if="q.keys.length">
          <tr><th>Server</th><th>Public key (SHA-256)</th><th v-if="q.tally">Mix</th></tr>
          <tr v-for="k in q.keys" :key="k.position">
            <td>{{ k.position }}: {{ election.mix_servers[k.position]?.node }}</td>
            <td class="mono">{{ k.fingerprint }}</td>
            <td v-if="q.tally">
              <template v-if="q.tally.steps[k.position]?.record_key">
                {{ q.tally.steps[k.position].info?.n }} mixed
              </template>
              <span v-else-if="q.tally.steps[k.position]" class="muted">mixing…</span>
              <span v-else class="muted">waiting</span>
            </td>
          </tr>
        </table>
        <template v-if="q.tally">
          <p v-if="q.tally.state === 'failed'" class="error">Count failed: {{ q.tally.error }}</p>
          <div v-else-if="q.tally.state === 'pending'" class="stack" role="status">
            <p class="row muted">
              <span class="spinner" aria-hidden="true"></span>
              <span>{{ countProgress(q)?.label ?? 'Counting…' }}</span>
            </p>
            <progress
              v-if="countProgress(q)"
              class="count"
              :value="countProgress(q)!.done"
              :max="countProgress(q)!.total"
              :aria-label="`Count of “${q.spec.title}”: step ${countProgress(q)!.done + 1} of ${countProgress(q)!.total}`"
            ></progress>
          </div>
          <p v-else class="success">
            Counted and verified: {{ q.tally.result?.counts.map((c, i) => `${q.spec.answers[i]} ${c}`).join(', ') }}<template
              v-if="q.tally.result?.blank"
              >, blank {{ q.tally.result.blank }}</template
            >.
            <template v-if="q.tally.discarded?.length"> {{ q.tally.discarded.length }} malformed left out.</template>
          </p>
        </template>
      </div>
    </div>

    <div class="card stack">
      <h2>Voter roll ({{ election.voter_count }})</h2>
      <div class="table-wrap" v-if="voters.length">
        <table>
          <tr><th>Login</th><th>Name</th><th>Email</th><th>Voter id</th><th>Added by</th></tr>
          <tr v-for="v in voters" :key="v.id">
            <td>{{ v.provider }}:{{ v.external_id }}</td>
            <td>{{ v.display_name }}</td>
            <td>{{ v.email }}</td>
            <td class="mono">{{ v.voter_id }}</td>
            <td>{{ v.self_enrolled ? 'joining' : 'a manager' }}</td>
          </tr>
        </table>
      </div>
      <p v-if="election.open_to.length" class="muted">
        Also open to everyone who logs in with {{ election.open_to.map(label).join(' or ') }}: they join this roll when they first vote.
      </p>
      <form v-if="draft" class="stack" @submit.prevent="addVoters">
        <label>
          <span>
            Add voters as CSV, one per line: <code>provider:username</code>, optionally <code>,email,name</code>
            (a header row <code>identity,email,display_name</code> is optional)
          </span>
          <textarea v-model="roll" rows="4" placeholder='cas:jdoe,jdoe@example.edu,"Doe, Jane"' class="mono" />
        </label>
        <div class="row">
          <button :disabled="!roll.trim()">Add to the roll</button>
          <label class="button">
            Upload a CSV file
            <input type="file" accept=".csv,text/csv,text/plain" hidden @change="uploadVoters" />
          </label>
        </div>
      </form>
    </div>

    <form class="card stack" @submit.prevent="saveManagers">
      <h2>Managers</h2>
      <label>
        <span>One identity per line (<code>provider:username</code>). Someone who has never logged in can manage once they do.</span>
        <textarea v-model="managersText" rows="3" class="mono" />
      </label>
      <div class="row">
        <button>Save managers</button>
        <label class="button">
          Add from a CSV file
          <input type="file" accept=".csv,text/csv,text/plain" hidden @change="uploadManagers" />
        </label>
      </div>
    </form>
  </template>
</template>
