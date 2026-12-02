import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  FlatList,
  TextInput,
  Modal,
} from 'react-native';
import { Header } from '../components/Header';
import { MobileTask } from '../types';
import { storage } from '../services/storage';
import { syncEngine } from '../services/sync_engine';
import { mobileApi } from '../services/api_client';
import { colors, radii, typography, spacing } from '../theme/tokens';

interface TasksScreenProps {
  onOpenPairing: () => void;
}

export const TasksScreen: React.FC<TasksScreenProps> = ({ onOpenPairing }) => {
  const [tasks, setTasks] = useState<MobileTask[]>([]);
  const [isModalOpen, setIsModalOpen] = useState<boolean>(false);
  const [newTitle, setNewTitle] = useState<string>('');
  const [newPriority, setNewPriority] = useState<'low' | 'medium' | 'high'>('medium');
  const [offlineQueueCount, setOfflineQueueCount] = useState<number>(0);
  const [isOnline, setIsOnline] = useState<boolean>(false);

  const loadTasks = () => {
    setTasks(storage.getCachedTasks());
    setOfflineQueueCount(storage.getOfflineQueue().length);
  };

  useEffect(() => {
    loadTasks();
    mobileApi
      .probeConnection()
      .then((probe) => setIsOnline(probe.connected))
      .catch(() => setIsOnline(false));
    // Attempt delta sync safely
    syncEngine
      .syncNow()
      .then((res) => {
        if (res.error && /revoked|expired/i.test(res.error)) {
          onOpenPairing();
          return;
        }
        loadTasks();
      })
      .catch(() => {
        // Offline or unauthenticated queue remains preserved locally
      });
  }, []);

  const handleToggleTask = async (task: MobileTask) => {
    const nextStatus = task.status === 'done' ? 'todo' : 'done';
    const updated: MobileTask = { ...task, status: nextStatus };
    await syncEngine.recordTaskMutation(updated, 'update');
    loadTasks();
  };

  const handleCreateTask = async () => {
    if (!newTitle.trim()) return;
    const task: MobileTask = {
      id: `task_${Date.now()}`,
      title: newTitle.trim(),
      priority: newPriority,
      status: 'todo',
      created_at: new Date().toISOString(),
      synced: false,
    };

    await syncEngine.recordTaskMutation(task, 'insert');
    setNewTitle('');
    setIsModalOpen(false);
    loadTasks();
  };

  const renderTask = ({ item }: { item: MobileTask }) => {
    const isDone = item.status === 'done';
    const priorityColor =
      item.priority === 'high'
        ? colors.rose
        : item.priority === 'medium'
        ? colors.amber
        : colors.cyan;

    return (
      <TouchableOpacity
        style={[styles.taskCard, isDone && styles.taskCardDone]}
        onPress={() => handleToggleTask(item)}
        activeOpacity={0.7}
      >
        <View style={[styles.checkbox, isDone && styles.checkboxDone]}>
          {isDone && <Text style={styles.checkmark}>✓</Text>}
        </View>

        <View style={styles.taskInfo}>
          <Text style={[styles.taskTitle, isDone && styles.taskTitleDone]}>
            {item.title}
          </Text>
          <View style={styles.taskMeta}>
            <View style={[styles.priorityBadge, { borderColor: priorityColor }]}>
              <Text style={[styles.priorityText, { color: priorityColor }]}>
                {item.priority.toUpperCase()}
              </Text>
            </View>
            <Text style={styles.metaTime}>
              {new Date(item.created_at).toLocaleDateString()}
            </Text>
          </View>
        </View>
      </TouchableOpacity>
    );
  };

  return (
    <View style={styles.container}>
      <Header title="Personal Tasks" isOnline={isOnline} onOpenPairing={onOpenPairing} />

      {offlineQueueCount > 0 && (
        <View style={styles.offlineBanner}>
          <Text style={styles.offlineBannerText}>
            {offlineQueueCount} mutation(s) queued offline. Will sync when Windows is reached.
          </Text>
        </View>
      )}

      <FlatList
        data={tasks}
        keyExtractor={(item) => item.id}
        renderItem={renderTask}
        contentContainerStyle={styles.list}
        ListEmptyComponent={
          <View style={styles.emptyContainer}>
            <Text style={styles.emptyTitle}>No Tasks Yet</Text>
            <Text style={styles.emptySubtitle}>
              Create a task below. It will automatically sync to your Windows desktop.
            </Text>
          </View>
        }
      />

      <TouchableOpacity
        style={styles.fab}
        onPress={() => setIsModalOpen(true)}
        activeOpacity={0.85}
      >
        <Text style={styles.fabText}>+</Text>
      </TouchableOpacity>

      {/* Create Task Modal */}
      <Modal visible={isModalOpen} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>New Task</Text>

            <TextInput
              style={styles.modalInput}
              placeholder="What needs to be done?"
              placeholderTextColor={colors.textMuted}
              value={newTitle}
              onChangeText={setNewTitle}
              autoFocus
            />

            <View style={styles.prioritySelector}>
              {(['low', 'medium', 'high'] as const).map((p) => (
                <TouchableOpacity
                  key={p}
                  style={[
                    styles.pOption,
                    newPriority === p && styles.pOptionActive,
                  ]}
                  onPress={() => setNewPriority(p)}
                >
                  <Text
                    style={[
                      styles.pOptionText,
                      newPriority === p && styles.pOptionTextActive,
                    ]}
                  >
                    {p.toUpperCase()}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>

            <View style={styles.modalActions}>
              <TouchableOpacity
                style={styles.modalCancel}
                onPress={() => setIsModalOpen(false)}
              >
                <Text style={styles.modalCancelText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={styles.modalSave}
                onPress={handleCreateTask}
              >
                <Text style={styles.modalSaveText}>Save Task</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  offlineBanner: {
    backgroundColor: colors.amberMuted,
    paddingVertical: 6,
    paddingHorizontal: spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: colors.amber,
  },
  offlineBannerText: {
    ...typography.caption,
    color: colors.amber,
    textAlign: 'center',
    fontSize: 11,
  },
  list: {
    padding: spacing.md,
    gap: spacing.sm,
    paddingBottom: 80,
  },
  taskCard: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: spacing.md,
    borderRadius: radii.lg,
    backgroundColor: colors.backgroundCard,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    gap: spacing.md,
  },
  taskCardDone: {
    opacity: 0.5,
  },
  checkbox: {
    width: 22,
    height: 22,
    borderRadius: 6,
    borderWidth: 1.5,
    borderColor: colors.borderStrong,
    alignItems: 'center',
    justifyContent: 'center',
  },
  checkboxDone: {
    backgroundColor: colors.emerald,
    borderColor: colors.emerald,
  },
  checkmark: {
    color: '#000000',
    fontSize: 13,
    fontWeight: '700',
  },
  taskInfo: {
    flex: 1,
    gap: 4,
  },
  taskTitle: {
    ...typography.bodyBold,
    fontSize: 14,
  },
  taskTitleDone: {
    textDecorationLine: 'line-through',
    color: colors.textMuted,
  },
  taskMeta: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  priorityBadge: {
    paddingHorizontal: 6,
    paddingVertical: 1,
    borderRadius: radii.sm,
    borderWidth: 1,
  },
  priorityText: {
    fontSize: 9,
    fontWeight: '700',
    fontFamily: 'monospace',
  },
  metaTime: {
    ...typography.caption,
    fontSize: 10,
  },
  emptyContainer: {
    padding: spacing.xxl,
    alignItems: 'center',
    gap: 8,
  },
  emptyTitle: {
    ...typography.h3,
  },
  emptySubtitle: {
    ...typography.caption,
    textAlign: 'center',
    maxWidth: 240,
  },
  fab: {
    position: 'absolute',
    right: 20,
    bottom: 20,
    width: 54,
    height: 54,
    borderRadius: 27,
    backgroundColor: colors.cyan,
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: colors.cyan,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.4,
    shadowRadius: 10,
    elevation: 8,
  },
  fabText: {
    fontSize: 28,
    fontWeight: '300',
    color: '#000000',
    marginTop: -2,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: colors.backgroundOverlay,
    justifyContent: 'flex-end',
  },
  modalContent: {
    backgroundColor: colors.backgroundElevated,
    borderTopLeftRadius: radii.xl,
    borderTopRightRadius: radii.xl,
    padding: spacing.lg,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    gap: spacing.md,
  },
  modalTitle: {
    ...typography.h2,
  },
  modalInput: {
    height: 48,
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    paddingHorizontal: spacing.md,
    color: colors.textPrimary,
  },
  prioritySelector: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  pOption: {
    flex: 1,
    paddingVertical: 8,
    borderRadius: radii.sm,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    alignItems: 'center',
  },
  pOptionActive: {
    backgroundColor: colors.cyanMuted,
    borderColor: colors.cyan,
  },
  pOptionText: {
    ...typography.caption,
    fontSize: 11,
    fontWeight: '600',
  },
  pOptionTextActive: {
    color: colors.cyan,
  },
  modalActions: {
    flexDirection: 'row',
    gap: spacing.md,
    marginTop: spacing.sm,
  },
  modalCancel: {
    flex: 1,
    height: 44,
    borderRadius: radii.md,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    borderColor: colors.borderSubtle,
  },
  modalCancelText: {
    color: colors.textSecondary,
    fontWeight: '600',
  },
  modalSave: {
    flex: 1,
    height: 44,
    borderRadius: radii.md,
    backgroundColor: colors.cyan,
    alignItems: 'center',
    justifyContent: 'center',
  },
  modalSaveText: {
    color: '#000000',
    fontWeight: '700',
  },
});
